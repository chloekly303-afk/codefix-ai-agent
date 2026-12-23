"""
知识点库：把「报错」翻译成「计算机专业课知识点」。

CodeFix 不只返回改好的代码，还会匹配一张知识卡片，帮助学生把 bug 和课堂知识对应起来。
"""

# 常见异常知识卡片
ERROR_KB = {
    "ZeroDivisionError": {
        "title": "除零错误：除数为 0",
        "cause": "除法 / 取模运算的右侧操作数为 0。空列表求平均值、计数器未初始化时最常出现。",
        "points": [
            "Python 中整数和浮点数除零都会抛出 ZeroDivisionError，必须先判断除数。",
            "求平均值前先判断 count 是否为 0，或者用 max(count, 1) 规避。",
            "数据分析场景下，建议显式返回 0 或 None，而不是让程序崩溃。",
        ],
        "tags": ["Python 基础", "异常处理"],
    },
    "IndexError": {
        "title": "索引越界：list index out of range",
        "cause": "访问的下标超出了列表的有效范围。Python 合法下标是 0 ~ len(list)-1。",
        "points": [
            "range(len(nums)) 生成的是 0..n-1，若写成 len(nums)+1 必然越界。",
            "循环遍历优先使用 for x in nums，避免手动维护下标。",
            "需要下标时可以用 enumerate(nums)，比 range(len(nums)) 更安全。",
        ],
        "tags": ["Python 基础", "数据结构"],
    },
    "KeyError": {
        "title": "字典键不存在",
        "cause": "用 d['key'] 读取了字典中不存在的键，Python 会直接抛 KeyError。",
        "points": [
            "不确定键是否存在时，使用 d.get('key', 默认值) 读取。",
            "in 运算符可以判断键是否存在：if 'key' in d。",
            "推荐使用 collections.defaultdict 给缺失键提供默认值。",
        ],
        "tags": ["Python 基础", "数据结构"],
    },
    "TypeError": {
        "title": "类型错误：操作数类型不匹配",
        "cause": "不同类型之间做了不支持的操作，例如字符串与整数相加、参数个数不匹配。",
        "points": [
            "Python 是强类型语言，'总分：' + 90 会报错，需要 str(90) 或 f-string。",
            "推荐使用 f-string：f'总分：{total}'，自动完成类型转换。",
            "函数参数数量不匹配也会报 TypeError，注意默认参数与关键字参数。",
        ],
        "tags": ["Python 基础", "类型系统"],
    },
    "NameError": {
        "title": "变量名未定义",
        "cause": "使用了一个从未赋值、拼写错误或作用域不可见的变量名。",
        "points": [
            "Python 变量必须先赋值再使用；检查拼写与大小写。",
            "函数内部的局部变量不会自动共享给外部，注意作用域。",
            "使用 IDE 的静态检查（如 pylint / ruff）可以提前发现未定义变量。",
        ],
        "tags": ["Python 基础", "作用域"],
    },
    "AttributeError": {
        "title": "属性不存在",
        "cause": "对象没有该属性或方法，常见于类型判断错误或方法名拼写错误。",
        "points": [
            "用 type(obj) / isinstance(obj, cls) 确认对象真实类型。",
            "可用 dir(obj) 查看对象支持的方法。",
            "字符串没有 append，拼接请使用 + 或 join。",
        ],
        "tags": ["Python 基础", "面向对象"],
    },
    "SyntaxError": {
        "title": "语法错误：代码无法被解析",
        "cause": "Python 解释器在编译阶段就失败了，常见原因：缺少冒号、括号不匹配、缩进错误。",
        "points": [
            "报错箭头指向的位置不一定是真正出错的位置，向上看一行往往更快。",
            "for / if / while / def / class 语句末尾必须有英文冒号。",
            "中英文标点混用（， ： ）也会导致 SyntaxError。",
        ],
        "tags": ["Python 基础", "代码规范"],
    },
    "IndentationError": {
        "title": "缩进错误",
        "cause": "Python 用缩进表示代码块，同一代码块的缩进必须完全一致（推荐 4 个空格）。",
        "points": [
            "不要混用 Tab 和空格，统一使用 4 个空格。",
            "代码块结束后要及时回退缩进层级。",
            "编辑器的“显示空白字符”功能可以快速定位缩进问题。",
        ],
        "tags": ["Python 基础", "代码规范"],
    },
    "EOFError": {
        "title": "输入流结束：input() 读不到数据",
        "cause": "程序调用了 input()，但运行环境没有提供标准输入（沙箱 / 在线判题常见）。",
        "points": [
            "线上环境建议把输入参数写成函数参数，而不是依赖 input()。",
            "本地调试可以用 sys.stdin 重定向模拟输入。",
            "在线判题请按题目格式从标准输入读取。",
        ],
        "tags": ["Python 基础", "输入输出"],
    },
    "FileNotFoundError": {
        "title": "文件不存在",
        "cause": "open() 打开的文件路径不存在，或相对路径与运行目录不一致。",
        "points": [
            "相对路径是基于「当前工作目录」解析的，不是脚本所在目录。",
            "用 os.path.dirname(__file__) 构造脚本旁边的路径。",
            "读取前用 os.path.exists(path) 做存在性判断。",
        ],
        "tags": ["操作系统", "文件系统"],
    },
    "ModuleNotFoundError": {
        "title": "模块未安装",
        "cause": "import 的第三方库没有安装，或虚拟环境装错了地方。",
        "points": [
            "使用 pip install 模块名 安装依赖。",
            "确认 pip 和 python 来自同一个虚拟环境。",
            "部署时把依赖写进 requirements.txt。",
        ],
        "tags": ["工程实践", "环境配置"],
    },
    "ConnectionRefusedError": {
        "title": "连接被拒绝：目标端口没有进程监听",
        "cause": "客户端发起 TCP 连接时服务端未启动，或 IP/端口写错。",
        "points": [
            "TCP 连接的前提是服务端已完成 bind + listen，客户端才能 connect。",
            "先启动服务端再启动客户端，或加超时与重试逻辑。",
            "用 netstat -ano 检查端口监听状态。",
        ],
        "tags": ["计算机网络", "TCP"],
    },
    "RecursionError": {
        "title": "递归过深：缺少终止条件",
        "cause": "递归函数没有正确收敛，超过 Python 默认递归深度（约 1000 层）。",
        "points": [
            "递归必须有终止条件（base case）。",
            "检查递归参数是否在向终止条件靠近。",
            "大规模递归可改写为迭代或加入记忆化缓存。",
        ],
        "tags": ["数据结构", "算法"],
    },
    "TimeoutError": {
        "title": "程序执行超时",
        "cause": "代码运行时间超过沙箱限制，通常是死循环或长时间的阻塞调用。",
        "points": [
            "检查 while 循环的退出条件是否会被更新。",
            "网络请求必须设置 timeout 参数。",
            "复杂计算可以评估时间复杂度，避免指数级算法。",
        ],
        "tags": ["程序设计", "性能"],
    },
    "RuntimeError": {
        "title": "运行时错误",
        "cause": "程序运行期间触发了未被归类为具体类型的异常，需要结合堆栈信息定位。",
        "points": [
            "从 traceback 最下面一行开始看异常类型，再往上找第一行业务代码。",
            "在可疑处加 print / logging 缩小范围。",
            "使用 try/except 捕获异常并打印上下文。",
        ],
        "tags": ["Python 基础", "调试"],
    },
}

# 根据代码内容补充的扩展知识卡片（帮助回答“这跟我的专业课有什么关系”）
TOPIC_CARDS = {
    "socket": {
        "title": "TCP 通信基础",
        "cause": "socket 编程顺序：服务端 socket → bind → listen → accept，客户端 socket → connect。",
        "points": [
            "bind 绑定 IP:端口，listen 把套接字变为被动监听状态。",
            "accept 会阻塞等待客户端连接，返回新的连接套接字。",
            "客户端 connect 前服务端必须已进入 listen 状态，否则 ConnectionRefusedError。",
        ],
        "tags": ["计算机网络"],
    },
    "recv": {
        "title": "TCP 字节流与粘包",
        "cause": "TCP 是字节流协议，recv 一次收到的数据长度不保证等于发送长度。",
        "points": [
            "应用层需要自己定义消息边界（长度前缀 / 分隔符）。",
            "recv(1024) 只是最多读取 1024 字节，不代表一次读完。",
            "UDP 才保留消息边界，但会丢包、乱序。",
        ],
        "tags": ["计算机网络"],
    },
    "thread": {
        "title": "线程与并发",
        "cause": "线程共享进程的地址空间，需要关注数据竞争与同步。",
        "points": [
            "CPython 的 GIL 使同一时刻只有一个线程执行字节码。",
            "共享变量修改需要 Lock 保护。",
            "I/O 密集型任务适合多线程，CPU 密集型适合多进程。",
        ],
        "tags": ["操作系统"],
    },
    "fork": {
        "title": "进程与 fork",
        "cause": "fork 会复制父进程的地址空间，父子进程拥有独立内存。",
        "points": [
            "fork 在子进程中返回 0，父进程中返回子进程 PID。",
            "写时复制（COW）让 fork 更高效。",
            "Windows 不支持 fork，可使用 multiprocessing 的 spawn 模式。",
        ],
        "tags": ["操作系统"],
    },
    "os.": {
        "title": "操作系统文件接口",
        "cause": "文件描述符是进程访问文件的句柄，open 后必须 close（或用 with 自动管理）。",
        "points": [
            "with open(...) 会在代码块结束时自动关闭文件，避免句柄泄漏。",
            "文件描述符数量有限，泄漏会导致 Too many open files。",
            "os.path 提供跨平台的路径处理能力。",
        ],
        "tags": ["操作系统"],
    },
    "asyncio": {
        "title": "协程与事件循环",
        "cause": "asyncio 通过事件循环调度协程，遇到 await 才切换任务。",
        "points": [
            "协程函数用 async def 定义，必须 await 或放进事件循环执行。",
            "阻塞调用（time.sleep、requests）会卡住整个事件循环。",
            "异步场景应使用 aiohttp / httpx.AsyncClient。",
        ],
        "tags": ["操作系统", "并发"],
    },
}


def knowledge_for(error_type: str, code: str) -> list:
    """返回本次诊断匹配到的知识卡片列表。"""
    cards = []
    card = ERROR_KB.get(error_type)
    if card:
        cards.append(
            {
                "title": card["title"],
                "cause": card["cause"],
                "points": card["points"],
                "tags": card["tags"],
            }
        )

    # 根据代码关键字补充一张专业课知识卡片（最多 2 张）
    lower = code.lower()
    for keyword, extra in TOPIC_CARDS.items():
        if keyword in lower:
            cards.append(
                {
                    "title": extra["title"],
                    "cause": extra["cause"],
                    "points": extra["points"],
                    "tags": extra["tags"],
                }
            )
            if len(cards) >= 2:
                break
    return cards
