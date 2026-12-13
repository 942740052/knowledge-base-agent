/* 演示环境（demo.*）前端契约。
   演示实例后端只注册只读路由（health / chat / knowledge / kb / models GET /
   agents GET / docs GET），没有 auth、sessions 与管理端接口——本模块集中提供
   「是不是演示环境」与占位登录态，其余模块一律用 isDemoHost 包裹分支，
   保证非演示环境行为零变化。 */

/** 演示环境判定：demo.* 子域（线上），或带 ?demo=1（本地调试） */
export const isDemoHost =
  /^demo\./i.test(location.hostname) || /[?&]demo=1(&|$)/.test(location.search)

/** 演示环境匿名用户（对外展示用；后端以 dependency_overrides 注入匿名身份） */
export const DEMO_USER = { id: 0, username: '演示用户', role: 'employee' as const }

/** 占位 token：演示环境无 auth 路由，只用于通过前端守卫与请求头 */
export const DEMO_TOKEN = 'demo-anonymous'

/** 演示环境补齐登录态（键名与 stores/auth.ts、api/client.ts 保持一致） */
export function ensureDemoSession(): void {
  if (!isDemoHost) return
  try {
    if (!sessionStorage.getItem('zhiku_token')) {
      sessionStorage.setItem('zhiku_token', DEMO_TOKEN)
    }
    if (!sessionStorage.getItem('zhiku_user')) {
      sessionStorage.setItem('zhiku_user', JSON.stringify(DEMO_USER))
    }
  } catch {
    /* 存储不可用（隐私模式）时放弃：只读页仍可浏览 */
  }
}
