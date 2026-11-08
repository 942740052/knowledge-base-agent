# IDE 自动删除未使用 import 导致编译「找不到符号」

> 创建日期：2026-09-04
> 最后更新：2026-09-04
> 关联模块：通用开发（适用 Android/Java 项目，Trae/VS Code/IDEA 类 IDE）

---

## 一、背景

在 Android 项目（OneApp 影视APP）中通过 AI 工具分两步修改同一个 Java 文件：
第一步 SearchReplace 只插入了 `import com.lingfeng.lfzy.top.model.response.MovieUpdatesResponse;`（此时方法体尚未写入，import 处于「未使用」状态）；
第二步再写入使用该类的方法体。结果 Gradle 编译报「找不到符号：MovieUpdatesResponse / CollectStatus」，排查耗时极长——文件明明存在、语法正确、UTF-8 编码正常。

---

## 二、核心经验

### 2.1 根因：IDE「保存时优化导入」删除暂未使用的 import

IDE 的 Optimize Imports on Save 功能在每次保存时自动移除「当前未被引用」的 import。
分步修改（先 import、后使用代码）时，第一步保存后 import 立即被 IDE 删除，第二步写入的使用代码引用裸类名 → 编译失败。

### 2.2 预防：同一文件的 import + 使用代码必须一次性修改完成

- 对同一文件的修改，把「新增 import」和「使用该 import 的代码」放在同一次编辑/同一次保存中完成
- 分步编辑无法避免时，改完后立刻检查 import 区是否完整再编译
- AI 工具编排多步编辑时，优先调整顺序：先写使用代码（可用全限定名），最后统一加 import；或一次性输出完整文件

### 2.3 诊断方法：三层定位法（从快到慢）

1. **手动 javac 独立验证**：`javac -encoding UTF-8 -d <输出目录> <文件...>` 单独编译涉事文件，exit 0 即证明文件本身无问题 → 问题在构建侧
2. **Gradle init 脚本打印源集**：确认编译任务的 source 集合确实包含该文件（排除源集配置/VFS 问题）
3. **重读文件 import 区**：对照报错的类名逐条核对 import 是否存在——本案例最终靠这步锁定根因

---

## 三、实践示例

Gradle init 脚本（诊断源集，`gradlew build -I diagnose.gradle`）：

```groovy
// 诊断源集-diagnose-sources.gradle
allprojects {
    tasks.withType(JavaCompile).configureEach {
        doFirst {
            println "=== ${project.name}:${name} source files (total: ${source.files.size()}) ==="
            source.files.each { f ->
                if (f.name.contains("CollectStatus") || f.name.contains("MovieUpdatesResponse")) {
                    println "FOUND: ${f}"
                }
            }
        }
    }
}
```

手动 javac 独立验证（需先补齐 classpath，或临时去掉对项目内其他类的依赖）：

```powershell
javac -encoding UTF-8 -d $env:TEMP\javac-check `
  "app\src\main\java\com\lingfeng\lfzy\top\model\response\MovieUpdatesResponse.java" `
  "app\src\main\java\com\lingfeng\lfzy\top\model\response\CollectStatus.java"
# exit 0 → 文件语法/编码无问题
```

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 编译报「找不到符号」但文件存在且语法正确 | IDE 保存时删除了暂未使用的 import | 重新补回 import；后续同文件修改一次性完成 |
| 怀疑 Gradle daemon VFS 陈旧 → 停 daemon 无效 | 非构建缓存问题 | 该假设排除，继续排查文件本身 |
| 怀疑增量编译缓存 → clean 重编无效 | 非 cache 问题 | 该假设排除 |
| `:app:clean` 后仍失败，一度以为是源集/编码问题 | 根因在 IDE 保存行为 | init 脚本证实源集正常后，重读文件锁定 import 缺失 |

排查路径参考（共 12 步）：重跑 → `--rerun-tasks` → 检查字节编码（UTF-8 正常）→ 重读语法 → clean → 手动 javac（通过，关键转折）→ 停 daemon → init 脚本打印源集（包含，排除构建侧）→ 重读 import 区 → 锁定根因。

---

## 五、关联资源

- 相关项目：`G:\Android_Code`（OneApp，问题出现于 ApiService.java）
- 相关文档：`G:\Android_Code\更新日志-changelog.md`（2026-09-03 修复条目）
- 相关模板：`E:\经验仓库\04-模板-templates\经验文档-模板-experience-template.md`

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-09-04 | 初始创建 |
