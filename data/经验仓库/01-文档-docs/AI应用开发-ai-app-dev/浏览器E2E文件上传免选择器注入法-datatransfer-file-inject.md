# 浏览器 E2E 文件上传免选择器注入法（DataTransfer + new File）

> 场景：企业知识库项目的对话附件上传（`input[type=file]` + Element Plus / 原生 change 监听）要在浏览器自动化（ZCode IAB / Playwright）里做 E2E，但 **IAB 明确不支持文件选择器**（`waitForEvent("filechooser")` / `fileChooser.setFiles` 报 `capability_unsupported`），原生 `<input type=file>` 也打不开系统对话框。

## 结论（可复用模板）

不碰文件选择器，**在页面上下文里直接构造 File 并注入 input**：

```js
// 在 tab.playwright.evaluate(...) 里执行
const inputs = Array.from(document.querySelectorAll('input[type="file"]'));
if (!inputs.length) throw new Error('页面上没有 file input（可能要点一下回形针按钮才渲染）');

const content = "第一步：打开水箱盖注入饮用水。\n第二步：放入咖啡粉。\n";
const dt = new DataTransfer();
dt.items.add(new File([content], "咖啡机使用说明.md", { type: "text/markdown" }));

const input = inputs[0];
input.files = dt.files;                                        // DataTransfer.files 可直接赋值
input.dispatchEvent(new Event("change", { bubbles: true }));   // 必须手动派发 change
```

要点：

1. **`input.files = dt.files` 是合法赋值**——`DataTransfer.files` 是唯一能以编程方式写进 `input.files` 的 FileList 来源（直接 `new FileList()` 不行）。
2. **`change` 事件必须手动派发**——程序化赋值不触发任何事件；Vue（v-model / @change）、Element Plus upload 都靠 change 拿文件。
3. **`bubbles: true`**——若 change 监听在父容器（事件委托）上，不冒泡就收不到。
4. 文件内容用字符串 `new File([str], name, {type})` 构造即可，无需真实文件系统。
5. 找不到 `input[type=file]` 时，通常上传组件是点击后才渲染 input，或 input 在按钮的 shadow/兄弟节点里——先触发一次「上传按钮」的 UI 流程再注入。

## 为什么不用别的路

| 方案 | 结果 |
|---|---|
| `tab.cua.click` 打开系统文件选择框 | 自动化环境里无法操作系统级对话框，卡死 |
| Playwright `setInputFiles` / filechooser | IAB 明确 `capability_unsupported` |
| 直接调上传 API（fetch /api/upload） | 只验证了后端；**前端 change → chips → 随请求携带的整条 UI 链路没被测到** |
| DataTransfer 注入（本文） | 走真实 change 事件链，前端状态真实更新，全链路可测 ✅ |

## 实测记录

企业知识库 v1.9.8 验证「引用来源卡·用户附件徽标」：注入 84 字 md 附件 → 「附件已解析：咖啡机使用说明.md（84 字）」芯片出现 → 提问 → 引用卡带「用户附件」徽标，全链路 PASS。可同法用于任何「上传 → 前端状态 → 提交」链路的 E2E。
