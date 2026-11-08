# Flash 游戏复刻 · 资源考古与外围界面移植方法论
# Flash Remake — Asset Archaeology & Peripheral UI Porting

> 来源项目：《冒险王之神兵物语》Flash → Web 完整复刻（2026-10）
> 适用场景：把无源码的 Flash 游戏/应用逐字复刻为 Web 版，特别是「资源导不全 → 外围界面/登录/菜单/存档」这类后期工作

---

## 一、核心结论（先看这 5 条）

1. **「导出资源少了」不等于「资源不存在」**：FFDec 的批量导出只覆盖它认为的常规路径；主时间轴上的库元件、无名 DefineSprite、SimpleButton 各态、Shape 底图，都要用 `-selectid` **按 character id 精确补导**。
2. **注册点（锚点）是 UI 摆放的唯一真相**：`sprite:svg` 导出帧 1 的外层 `<g transform="matrix(...,e,f)">` 的 (e,f) = 符号原点在画布内的位置；「摆放坐标 − 锚点」才是像素级正确的画法。特效、面板、按钮、过场全通用。
3. **坐标不要手抄，去结构数据里取**：把 `-swf2xml` 产物解析成 `SYMBOLS[id]`（子件名/坐标/缩放入表），后续所有布局（按钮热区、挂点、面板）都从它取值。
4. **文本资产在 XML 里**：`DefineEditTextTag` 的 `initialText` 是**属性**不是子项；加载页/协议/说明文字常以整块 HTML 形式烘焙其中，正则按属性抓即可拿到逐字文案。
5. **DOM 覆盖层 = 复杂 UI 的最优解**：输入框/滚动文本/勾选这些 Flash 控件，用 DOM 覆盖在 canvas 上（定位 = canvas.offset + AS3 坐标；`pointer-events:none` + 交互元素单独恢复，才能穿透点击到画布热区），比在 canvas 里造控件快一个数量级。

## 二、可复用操作清单（FFDec）

```powershell
# 1) 查标签清单（找 character id / 类型 / 帧数）
ffdec-cli -dumpSWF game.swf > tags.txt

# 2) 按 id 精确导出（可一次多个）：精灵 / 按钮（含 up/over/down/hittest 四态）/ 形状
ffdec-cli -selectid 2662,2661 -format sprite:webp -export sprite outdir game.swf
ffdec-cli -selectid 1381,1447  -format button:webp -export button outdir game.swf
ffdec-cli -selectid 1410       -format shape:webp  -export shape  outdir game.swf

# 3) 注册点：拿帧 1 的 SVG，读外层 <g matrix> 的 (e,f)
ffdec-cli -selectid <ids> -format sprite:svg -export sprite outdir game.swf

# 4) 主时间轴结构：DefineSceneAndFrameLabelData（场景/帧标签）+ 逐帧导出
ffdec-cli -format frame:webp -export frame outdir game.swf
```

## 三、踩过的坑（每条都有血泪）

| 坑 | 现象 | 解法 |
|---|---|---|
| `-selectid` 用了合成 id | 导出空跑、0 文件 | 必须用 SWF 里的**真实 character id**；工程内若给清单条目分配过合成 id，锚点/复查脚本要回退到真实 id |
| 按钮各态为空 | 导出 1×1 空图，以为资源缺失 | 那是不带美术的**不可见热区按钮**，可见文字/图形在别的图层烘焙；照结构数据摆可见底图 + 用热区接收点击即可 |
| XML 正则漏文本 | 提取到 0 字符 | `initialText` 是属性；用 `characterID="(\d+)"[^>]*?initialText="([^"]*)"` |
| HTML 属性里的双引号 | DOM 面板输入框全叠在原点 | innerHTML 的 `style="..."` 内不能出现 `"`；`font:14px/20px SimSun`（不带引号） |
| Map 属性撞方法名 | `TypeError: xxx is not a function` | 构造属性勿与原型方法同名（如 `imageByName`）|
| 静态服务器不发热缓存头 | 改完代码浏览器仍跑旧模块 | 换端口重启静态服务最稳；或等启发式缓存过期再验证 |
| 底图烘焙了别的状态 | 翻页/切态时透出旧内容 | 用同底色矩形覆盖内容区（记录色值），再画新内容 |

## 四、原版「怪癖」的判定原则

复刻时遇到「看起来像 bug」的行为，先查 `saveRoleDate`/调用点等**调用链**而不是改代码。本项目实例：
- 通关后回新手村而不是主菜单（gotoMain → beginFight(0)）；
- 快速进入按钮在 SWF 里被放到舞台外 + alpha=0（实际不可点）→ 忠实做法是保留不可点，仅在「后端不可达」时按既定降级决策兜底暴露；
- 建档不落盘直到首次胜关（同步调用只挂在 deleteGame(true)）；
- 改键面板恒以默认键表初始化（显示与存档分离）——这些都是**原版行为**，写进注释别"修好"。

## 五、验收口径（本方法论配套）

1. 冒烟链路：`加载页 → 登录/会话恢复 → 主菜单 → 单/双人 → 建档 → 过场 → 新手村 → 移动`，全链路 0 JS error。
2. 性能探针（浏览器控制台）：`__game.runFrames(n)` 包 `performance.now()` 采样，取 P50/P95/Max；空载/带怪各测一组。
3. 会话与存档：服务端接口用 PowerShell/curl 直测（注册→登录→读写档→坏令牌），客户端用「刷新→继续游戏」验证持久化。
4. 静态审计：新模块交付前，用一个子代理做 AS3↔Web 逐条对照（映射表逐值、文案逐字、分支逐条），产出差异清单再修。

---

> 关联资产：`工具-tools/生成界面锚点-generate-ui-anchors.mjs`、`接入界面美术-import-ui-art.mjs`、`提取协议文本-extract-agreement.mjs`（同项目内固化，可作其他 Flash 复刻项目的模板）