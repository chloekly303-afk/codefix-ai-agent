// 动效开关：系统「减少动态效果」或用户在偏好设置里关闭动效时，跳过所有动画。
export function animationsEnabled() {
  if (typeof window === 'undefined') return false
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return false
  return document.documentElement.dataset.motion !== 'off'
}
