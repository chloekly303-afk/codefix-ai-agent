"""
CodeFix Agent 核心。

一次诊断由四步组成：
1. run_code   —— 在独立子进程中真实运行用户代码，捕获 stdout / stderr / traceback；
2. analyze    —— 优先调用 DeepSeek-Coder 生成修复方案；没有 API Key 或调用失败时，
                 自动降级到本地规则引擎（比赛演示默认走这条路径，保证流程不中断）；
3. verify     —— 把修复后的代码再跑一遍，验证异常是否真的消失；
4. knowledge  —— 结合异常类型和代码关键字，匹配计算机专业知识点卡片。

注意：子进程沙箱只提供“超时 + 独立工作目录 + 隔离环境变量”的基础保护，
适合比赛演示与教学场景，不应直接暴露在公网运行任意代码。
"""
from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

import httpx

import config
from knowledge import knowledge_for

# ---------------------------------------------------------------------------
# 一、代码执行
# ---------------------------------------------------------------------------


def _as_text(value) -> str:
    """把 subprocess 返回的 bytes / str 统一成字符串。"""
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _safe_env() -> dict:
    """构造子进程环境变量：只保留运行必需项，避免把 API Key 泄漏给用户代码。"""
    keep = ["PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE"]
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _parse_error(stderr: str) -> dict:
    """从 stderr 中提取异常类型、消息与出错行号。"""
    lines = [line for line in stderr.strip().splitlines() if line.strip()]
    if not lines:
        return {"type": "", "message": "", "line": None}

    last = lines[-1].strip()
    match = re.match(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning|Timeout))\s*:?\s*(.*)$", last)
    if match:
        error_type, message = match.group(1), match.group(2)
    else:
        # 例如 "KeyboardInterrupt" / "SystemExit: 1" 这类没有 Error 后缀的异常
        simple = re.match(r"^([A-Za-z_][\w.]*)\s*:?\s*(.*)$", last)
        error_type, message = (simple.group(1), simple.group(2)) if simple else ("UnknownError", last)

    line_no = None
    file_matches = re.findall(r'File "[^"]*", line (\d+)', stderr)
    if file_matches:
        line_no = int(file_matches[-1])
    else:
        # SyntaxError 的格式：File "main.py", line 3
        syntax = re.search(r"line (\d+)", stderr)
        if syntax:
            line_no = int(syntax.group(1))
    return {"type": error_type, "message": message.strip(), "line": line_no}


def run_code(code: str, timeout: float | None = None) -> dict:
    """
    在临时目录中运行一段 Python 代码。

    返回结构：
      ran:       是否成功启动并返回
      timed_out: 是否超时
      stdout/stderr/traceback
      error:     {type, message, line}，没有异常时为 None
    """
    timeout = timeout or config.EXEC_TIMEOUT
    result = {
        "ran": False,
        "timed_out": False,
        "stdout": "",
        "stderr": "",
        "traceback": "",
        "error": None,
        "duration_ms": 0,
    }

    # 语法错误在编译阶段就能拿到精确行号，不必真的执行
    try:
        compile(code, "main.py", "exec")
    except SyntaxError as exc:
        # IndentationError / TabError 都是 SyntaxError 的子类，这里保留精确类型
        error_type = type(exc).__name__
        stderr = f'  File "main.py", line {exc.lineno}\n    {exc.text or ""}{error_type}: {exc.msg}'
        result.update(
            ran=True,
            stderr=stderr,
            traceback=stderr,
            error={"type": error_type, "message": exc.msg, "line": exc.lineno},
            duration_ms=0,
        )
        return result

    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="codefix_") as workdir:
        script = Path(workdir) / "main.py"
        script.write_text(code, encoding="utf-8")
        try:
            completed = subprocess.run(
                [sys.executable, str(script)],
                cwd=workdir,
                env=_safe_env(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            result["ran"] = True
            result["stdout"] = _as_text(completed.stdout)
            result["stderr"] = _as_text(completed.stderr)
        except subprocess.TimeoutExpired as exc:
            result["ran"] = True
            result["timed_out"] = True
            result["stdout"] = _as_text(exc.stdout)
            result["stderr"] = _as_text(exc.stderr)
            result["error"] = {
                "type": "TimeoutError",
                "message": f"代码运行超过 {timeout:g} 秒仍未结束，通常是死循环或长时间阻塞。",
                "line": None,
            }
        except Exception as exc:  # 启动失败等极端情况
            result["stderr"] = f"{type(exc).__name__}: {exc}"
            result["error"] = {"type": type(exc).__name__, "message": str(exc), "line": None}

    result["duration_ms"] = int((time.perf_counter() - started) * 1000)

    if result["stderr"] and not result["timed_out"]:
        result["traceback"] = result["stderr"]
        parsed = _parse_error(result["stderr"])
        if parsed["type"]:
            result["error"] = parsed
    return result


# ---------------------------------------------------------------------------
# 二、本地规则引擎（无 API Key 时的演示兜底）
# ---------------------------------------------------------------------------


def _replace_line(code: str, line_no: int, new_line: str) -> str:
    lines = code.splitlines(keepends=True)
    if not line_no or line_no < 1 or line_no > len(lines):
        return code
    indent = re.match(r"^(\s*)", lines[line_no - 1]).group(1)
    ending = "\n" if lines[line_no - 1].endswith("\n") else ""
    lines[line_no - 1] = indent + new_line.strip() + ending
    return "".join(lines)


def _find_line(code: str, pattern: str) -> int | None:
    for index, line in enumerate(code.splitlines(), start=1):
        if re.search(pattern, line):
            return index
    return None


def _add_import(code: str, statement: str) -> str:
    if statement in code:
        return code
    lines = code.splitlines(keepends=True)

    # 跳过开头的注释 / 空行 / from __future__，把 import 放在合适位置
    insert_at = 0
    for index, line in enumerate(lines[:15]):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'''"):
            insert_at = index + 1
            continue
        if stripped.startswith("from __future__"):
            insert_at = index + 1
            continue
        break
    lines.insert(insert_at, statement + "\n")
    return "".join(lines)


def _fix_zero_division(code: str, error: dict) -> tuple[str, str] | None:
    """avg = total / count  ->  avg = total / count if count else 0"""
    pattern_name = r"^(\s*)([A-Za-z_]\w*)\s*=\s*(.+?)\s*/\s*([A-Za-z_]\w*)\s*$"
    pattern_len = r"^(\s*)([A-Za-z_]\w*)\s*=\s*(.+?)\s*/\s*len\((\w+)\)\s*$"
    candidates = []
    error_line = error.get("line")
    if error_line:
        candidates.append(error_line)
    candidates.extend(range(1, len(code.splitlines()) + 1))

    seen = set()
    for index in candidates:
        if index in seen or index < 1 or index > len(code.splitlines()):
            continue
        seen.add(index)
        line = code.splitlines()[index - 1]
        match = re.match(pattern_name, line)
        guard = re.match(pattern_len, line)
        if match:
            _, target, left, divisor = match.groups()
            return _replace_line(code, index, f"{target} = {left} / {divisor} if {divisor} else 0"), "除法前先判断除数是否为 0，避免 ZeroDivisionError。"
        if guard:
            _, target, left, seq = guard.groups()
            return _replace_line(code, index, f"{target} = {left} / len({seq}) if {seq} else 0"), "先判断列表是否为空，再计算平均值。"
    return None


def _fix_index_error(code: str, error: dict) -> tuple[str, str] | None:
    """range(len(x) + 1) -> range(len(x))，并兼容空格写法。"""
    for index, line in enumerate(code.splitlines(), start=1):
        if re.search(r"range\s*\(\s*len\s*\([^)]*\)\s*\+\s*1\s*\)", line):
            fixed = re.sub(r"range\s*\(\s*len\s*\(([^)]*)\)\s*\+\s*1\s*\)", r"range(len(\1))", line)
            return _replace_line(code, index, fixed), "range(len(x) + 1) 会多迭代一次，最后一步访问 x[len(x)] 越界。"
    return None


def _fix_key_error(code: str, error: dict) -> tuple[str, str] | None:
    """把报错的字典取值 d['key'] 改成 d.get('key', 0)。"""
    key_match = re.search(r"['\"]([^'\"]+)['\"]", error.get("message", ""))
    if not key_match:
        return None
    key = key_match.group(1)
    pattern = re.compile(r"(\b[A-Za-z_]\w*)\s*\[\s*(['\"])" + re.escape(key) + r"\2\s*\]")

    def to_get(match):
        return f"{match.group(1)}.get({match.group(2)}{key}{match.group(2)}, 0)"

    fixed_code, count = pattern.subn(to_get, code)
    if count:
        return fixed_code, f"字典中不存在键 {key!r}，用 get() 提供默认值，避免 KeyError。"
    return None


def _fix_type_error(code: str, error: dict) -> tuple[str, str] | None:
    message = error.get("message", "")

    # 情况 1：字符串与数字相加
    if "can only concatenate str" in message or "unsupported operand type" in message:
        changed = False
        lines = code.splitlines(keepends=True)
        for index, line in enumerate(lines):
            if not re.search(r"['\"]", line):
                continue
            # 变量 + "字符串"
            new_line = re.sub(r"(?<![\w(])([A-Za-z_]\w*)\s*\+\s*(?=['\"])", r"str(\1) + ", line)
            # "字符串" + 变量（已经包了 str() 的跳过）
            new_line = re.sub(r"\+\s+([A-Za-z_]\w*)(?![\w(])", r"+ str(\1)", new_line)
            if new_line != line:
                lines[index] = new_line
                changed = True
        if changed:
            return "".join(lines), "Python 不允许 str 与 int 直接相加，用 str() 显式转换或改用 f-string。"

    # 情况 2：生成器 / 视图对象不能下标访问
    if "not subscriptable" in message:
        lines = code.splitlines(keepends=True)
        for index, line in enumerate(lines):
            if "[" not in line or "list(" in line:
                continue
            new_line = re.sub(r"([A-Za-z_][\w.]*\([^()]*\))\s*\[", r"list(\1)[", line)
            if new_line != line:
                lines[index] = new_line
                return "".join(lines), "hosts() / keys() 返回的是生成器或视图对象，先转成 list 再按下标访问。"
    return None


def _fix_file_not_found(code: str, error: dict) -> tuple[str, str] | None:
    path_match = re.search(r"No such file or directory:\s*['\"]([^'\"]+)['\"]", error.get("message", ""))
    if not path_match:
        return None
    path = path_match.group(1)
    line_no = error.get("line") or _find_line(code, r"\bopen\s*\(")
    if not line_no:
        return None
    lines = code.splitlines(keepends=True)
    indent = re.match(r"^(\s*)", lines[line_no - 1]).group(1)
    var = "_codefix_path"
    guard = (
        f"{indent}{var} = {path!r}\n"
        f"{indent}if not os.path.exists({var}):\n"
        f"{indent}    with open({var}, 'w', encoding='utf-8') as _f:\n"
        f"{indent}        _f.write('')\n"
    )
    lines.insert(line_no - 1, guard)
    fixed = "".join(lines)
    return _add_import(fixed, "import os"), f"文件 {path} 不存在，运行前先检查并创建占位文件。"


def _fix_name_error(code: str, error: dict) -> tuple[str, str] | None:
    match = re.search(r"name ['\"]([^'\"]+)['\"] is not defined", error.get("message", ""))
    if not match:
        return None
    name = match.group(1)
    defined = set(re.findall(r"^\s*([A-Za-z_]\w*)\s*=", code, re.M))
    defined.update(re.findall(r"^\s*def\s+([A-Za-z_]\w*)", code, re.M))
    defined.discard(name)
    close = difflib.get_close_matches(name, list(defined), n=1, cutoff=0.55)
    if not close:
        return None
    correct = close[0]
    fixed = re.sub(rf"\b{re.escape(name)}\b", correct, code)
    return fixed, f"变量名 {name!r} 拼写错误，应该是 {correct!r}。"


def _fix_syntax_error(code: str, error: dict) -> tuple[str, str] | None:
    original = code
    lines = code.splitlines(keepends=True)

    # 1）关键字行缺少英文冒号
    for index, line in enumerate(lines):
        stripped = line.rstrip("\n")
        if re.match(r"^\s*(if|elif|else|for|while|def|class|try|except|finally|with)\b", stripped):
            if not stripped.rstrip().endswith(":") and not stripped.rstrip().endswith("\\"):
                # 去掉行尾注释后再判断
                body = re.sub(r"\s+#.*$", "", stripped).rstrip()
                if not body.endswith(":"):
                    lines[index] = body + ":\n"
                    fixed = "".join(lines)
                    try:
                        compile(fixed, "main.py", "exec")
                    except SyntaxError:
                        lines[index] = line
                        continue
                    return fixed, "Python 的复合语句末尾必须带英文冒号。"

    # 2）中英文标点混用（只在包含关键字或明显不是字符串的行上替换）
    punctuation = {"：": ":", "，": ",", "；": ";", "（": "(", "）": ")"}
    changed = False
    for index, line in enumerate(lines):
        if line.lstrip().startswith(("'", '"', "#")) or line.count('"') >= 2:
            continue
        new_line = line
        for cn, en in punctuation.items():
            new_line = new_line.replace(cn, en)
        if new_line != line:
            lines[index] = new_line
            changed = True
    if changed:
        fixed = "".join(lines)
        try:
            compile(fixed, "main.py", "exec")
            return fixed, "代码中混入了中文标点，Python 只识别英文半角符号。"
        except SyntaxError:
            pass

    return None


def _fix_timeout(code: str, error: dict) -> tuple[str, str] | None:
    """给缺少退出条件的 while True 增加计数器保护。"""
    lines = code.splitlines()
    for index, line in enumerate(lines):
        if not re.match(r"^\s*while\s+True\s*:", line):
            continue
        indent = re.match(r"^(\s*)", line).group(1)
        block = "\n".join(lines[index + 1:index + 12])
        if re.search(r"\b(break|return|raise)\b", block):
            continue
        new_line = (
            f"{indent}_codefix_guard = 0\n"
            f"{line}\n"
            f"{indent}    _codefix_guard += 1\n"
            f"{indent}    if _codefix_guard > 1000:\n"
            f"{indent}        break"
        )
        lines[index] = new_line
        return "\n".join(lines) + "\n", "while True 缺少退出条件，加入计数器保护避免死循环。"
    return None


def _fix_connection_refused(code: str, error: dict) -> tuple[str, str] | None:
    """把 connect 包进 try/except，给出可读提示并优雅退出。"""
    line_no = _find_line(code, r"\.connect\s*\(")
    if not line_no:
        return None
    lines = code.splitlines(keepends=True)
    original = lines[line_no - 1].rstrip("\n")
    indent = re.match(r"^(\s*)", original).group(1)
    wrapped = (
        f"{indent}try:\n"
        f"{indent}    {original.strip()}\n"
        f"{indent}except ConnectionRefusedError:\n"
        f"{indent}    print('无法连接服务端：请先启动服务端，并确认 IP 与端口正确。')\n"
        f"{indent}    raise SystemExit(0)\n"
    )
    lines[line_no - 1] = wrapped
    return "".join(lines), "TCP 连接前服务端必须已完成 bind + listen；这里增加失败提示，避免直接崩溃。"


def _local_diagnose(code: str, execution: dict) -> dict:
    """本地规则引擎：不依赖任何外部服务，保证演示可跑通。"""
    error = execution.get("error")
    if not error:
        suggestions = []
        if "input(" in code:
            suggestions.append("代码使用了 input()，在线沙箱没有标准输入，建议改为函数参数。")
        if "except:" in code:
            suggestions.append("避免裸 except，明确捕获具体异常类型。")
        if "/" in code:
            suggestions.append("除法前建议判断除数是否为 0。")
        return {
            "error_type": "",
            "summary": "代码运行成功，没有捕获到异常",
            "root_cause": "本次执行过程中标准错误为空，程序正常结束。",
            "fix_strategy": "无需修复。可以继续补充边界条件与异常处理，让代码更健壮。",
            "fixed_code": code,
            "explanation": "CodeFix 已真实运行代码并捕获运行结果。当前代码能够正常执行；"
            "你可以在输入页加入更多边界用例，再发起一次诊断。",
            "key_points": suggestions,
            "fixed": False,
        }

    error_type = error.get("type", "")
    fixers = {
        "ZeroDivisionError": _fix_zero_division,
        "IndexError": _fix_index_error,
        "KeyError": _fix_key_error,
        "TypeError": _fix_type_error,
        "FileNotFoundError": _fix_file_not_found,
        "NameError": _fix_name_error,
        "SyntaxError": _fix_syntax_error,
        "IndentationError": _fix_syntax_error,
        "TimeoutError": _fix_timeout,
        "ConnectionRefusedError": _fix_connection_refused,
    }
    fixer = fixers.get(error_type)
    outcome = fixer(code, error) if fixer else None

    if outcome:
        fixed_code, strategy = outcome
    else:
        fixed_code = code
        strategy = "本地规则引擎暂未覆盖该异常，建议配置 DEEPSEEK_API_KEY 获取模型级修复。"

    card = knowledge_for(error_type, code)
    cause = card[0]["cause"] if card else error.get("message", "")

    # 让报告右侧的“一句话结论”真正概括问题，而不是重复异常类型
    summary_map = {
        "ZeroDivisionError": "除数为 0，计算前缺少边界校验",
        "IndexError": "索引超出列表范围，访问了不存在的下标",
        "KeyError": "读取了字典中不存在的键",
        "TypeError": "数据类型不匹配，运算无法完成",
        "FileNotFoundError": "运行依赖的文件不存在",
        "SyntaxError": "语法错误：缺少符号或标点",
        "IndentationError": "缩进层级不一致，代码块无法解析",
        "NameError": "使用了未定义的变量名",
        "TimeoutError": "代码超时，疑似死循环或长时间阻塞",
        "ConnectionRefusedError": "TCP 连接被拒绝，服务端尚未就绪",
    }
    summary = summary_map.get(error_type)
    if error_type == "KeyError":
        key_match = re.search(r"['\"]([^'\"]+)['\"]", error.get("message", ""))
        if key_match:
            summary = f"字典中不存在键 {key_match.group(1)!r}，缺少默认值"
    if error_type == "NameError":
        name_match = re.search(r"name ['\"]([^'\"]+)['\"]", error.get("message", ""))
        if name_match:
            summary = f"变量 {name_match.group(1)!r} 未定义，可能是拼写错误"
    if error_type == "TypeError":
        message = error.get("message", "")
        if "not subscriptable" in message:
            summary = "生成器或视图对象不能直接下标，需要先转成 list"
        elif "can only concatenate str" in message or "unsupported operand" in message:
            summary = "字符串与数字直接相加，需要显式类型转换"
    if not summary:
        summary = f"{error_type}：{error.get('message') or '运行异常'}"

    return {
        "error_type": error_type,
        "summary": summary,
        "root_cause": cause,
        "fix_strategy": strategy,
        "fixed_code": fixed_code,
        "explanation": (
            f"程序在第 {error.get('line') or '?'} 行抛出 {error_type}。"
            f"{cause} CodeFix 已根据本地规则生成修复代码，并会在沙箱里重新运行验证。"
            if outcome else
            f"程序抛出了 {error_type}：{error.get('message', '')}。当前演示环境未配置模型 Key，"
            "已输出异常定位与知识点，配置 DEEPSEEK_API_KEY 后可获得完整修复代码。"
        ),
        "key_points": [],
        "fixed": bool(outcome),
    }


# ---------------------------------------------------------------------------
# 三、DeepSeek-Coder 分析
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """你是 CodeFix，一位面向计算机专业学生的代码诊断助教。
你的任务：阅读用户代码和真实运行结果，定位 bug，给出可直接运行的完整修复代码，并用课堂知识点解释原因。

必须只输出一个 JSON 对象，不要输出 Markdown 代码围栏或任何多余文字。JSON 字段：
{
  "error_type": "异常类型，例如 ZeroDivisionError；没有异常时写 NoError",
  "summary": "一句话概括问题（30 字以内）",
  "root_cause": "根本原因，面向学生，具体到代码行为",
  "fix_strategy": "修复思路，一到两句话",
  "fixed_code": "修复后的完整可运行代码（必须包含全部 import，不要省略）",
  "explanation": "结合 Python / 操作系统 / 计算机网络等课程知识的详细讲解",
  "key_points": ["知识点 1", "知识点 2", "知识点 3"]
}

要求：
1. 修复代码必须保持原有业务意图，只做必要修改，不要整段重写；
2. 如果代码本身能运行，error_type 写 NoError，fixed_code 输出可选的健壮性改进版；
3. 不要输出除 JSON 以外的内容。"""


def _llm_diagnose(code: str, language: str, execution: dict) -> dict:
    """调用 DeepSeek-Coder，返回结构化诊断结果；失败时抛异常交给上层降级。"""
    stdout = (execution.get("stdout") or "")[-3000:]
    stderr = (execution.get("stderr") or "")[-6000:]
    error = execution.get("error") or {}

    user_prompt = f"""语言：{language}
异常类型：{error.get('type') or '无'}
异常信息：{error.get('message') or '无'}
出错行号：{error.get('line') or '无'}
是否超时：{'是' if execution.get('timed_out') else '否'}

原始代码：
```python
{code}
```

程序标准输出：
```
{stdout}
```

程序标准错误 / traceback：
```
{stderr}
```

请严格按系统提示的 JSON 格式返回诊断结果。"""

    url = config.DEEPSEEK_BASE_URL.rstrip("/") + "/chat/completions"
    response = httpx.post(
        url,
        headers={
            "Authorization": f"Bearer {config.DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": config.DEEPSEEK_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 3000,
            "response_format": {"type": "json_object"},
            "stream": False,
        },
        timeout=config.DEEPSEEK_TIMEOUT,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]

    # 兼容模型偶尔返回 Markdown 围栏的情况
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.S)
    data = json.loads(content)
    fixed_code = data.get("fixed_code") or code
    return {
        "error_type": data.get("error_type") or error.get("type", ""),
        "summary": data.get("summary") or "已完成代码诊断",
        "root_cause": data.get("root_cause") or "",
        "fix_strategy": data.get("fix_strategy") or "",
        "fixed_code": fixed_code,
        "explanation": data.get("explanation") or "",
        "key_points": data.get("key_points") or [],
        "fixed": fixed_code.strip() != code.strip(),
    }


# ---------------------------------------------------------------------------
# 四、对外入口：一次完整的诊断
# ---------------------------------------------------------------------------


def _build_knowledge(error_type: str, code: str, llm_result: dict | None) -> list:
    cards = knowledge_for(error_type, code)
    if llm_result and llm_result.get("key_points"):
        cards.append(
            {
                "title": "AI 助教补充讲解",
                "cause": llm_result.get("summary") or "",
                "points": llm_result["key_points"][:4],
                "tags": ["DeepSeek-Coder"],
            }
        )
    return cards[:3]


def diagnose(code: str, language: str = "python") -> dict:
    """执行一次完整诊断。调用方负责校验订单是否已支付、是否已经调用过。"""
    if not code or not code.strip():
        raise ValueError("代码不能为空")
    if len(code) > config.MAX_CODE_LENGTH:
        raise ValueError(f"代码长度超过限制（最多 {config.MAX_CODE_LENGTH} 字符）")

    execution = run_code(code)
    llm_error = ""

    llm_result = None
    if config.DEEPSEEK_API_KEY:
        try:
            llm_result = _llm_diagnose(code, language, execution)
        except Exception as exc:  # 网络 / 额度 / 返回格式问题都降级，不阻塞演示
            llm_error = f"{type(exc).__name__}: {exc}"
            traceback.print_exc()

    engine = "deepseek-coder" if llm_result else "local-rules"
    analysis = llm_result or _local_diagnose(code, execution)

    fixed_code = analysis.get("fixed_code") or code
    verify = None
    if fixed_code.strip() != code.strip():
        verify = run_code(fixed_code, timeout=config.VERIFY_TIMEOUT)

    error = execution.get("error")
    return {
        "language": language,
        "engine": engine,
        "engine_label": "DeepSeek-Coder" if engine == "deepseek-coder" else "本地规则引擎（演示模式）",
        "llm_error": llm_error,
        "original_code": code,
        "error": {
            "type": error.get("type", "") if error else "",
            "message": error.get("message", "") if error else "",
            "line": error.get("line") if error else None,
            "traceback": execution.get("traceback", ""),
        },
        "execution": {
            "stdout": execution.get("stdout", ""),
            "stderr": execution.get("stderr", ""),
            "timed_out": execution.get("timed_out", False),
            "duration_ms": execution.get("duration_ms", 0),
        },
        "diagnosis": {
            "summary": analysis.get("summary", ""),
            "root_cause": analysis.get("root_cause", ""),
            "fix_strategy": analysis.get("fix_strategy", ""),
            "explanation": analysis.get("explanation", ""),
        },
        "fixed_code": fixed_code,
        "verify": (
            {
                "ok": bool(verify.get("ran") and not verify.get("error") and not verify.get("timed_out")),
                "stdout": verify.get("stdout", ""),
                "stderr": verify.get("stderr", ""),
                "error_type": (verify.get("error") or {}).get("type", ""),
                "timed_out": verify.get("timed_out", False),
                "duration_ms": verify.get("duration_ms", 0),
            }
            if verify
            else {
                "ok": False,
                "stdout": "",
                "stderr": "",
                "error_type": "",
                "timed_out": False,
                "duration_ms": 0,
            }
        ),
        "knowledge": _build_knowledge(analysis.get("error_type") or (error or {}).get("type", ""), code, llm_result),
    }
