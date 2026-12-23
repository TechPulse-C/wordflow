# 词境 · WordFlow（多词库版）

把单词放回语境里的单文件背单词应用。覆盖 **7 套考试词库、17,870 个单词**：四级、六级、考研、雅思、托福、专四、专八。离线可用，进度存在本机浏览器；每个例句里的单词都可点击查义，并标注是否属于当前词库。

- GitHub 仓库：<https://github.com/TechPulse-C/wordflow>
- 在线使用（GitHub Pages）：<https://techpulse-c.github.io/wordflow/>
- 工程结构与实现步骤见 `docs/实现说明.md`；根目录 `rebuild.ps1` 可一键重建。
- 仓库不直接存放约 280 MB 的原始词书与 ECDICT，运行 `python scripts/fetch_sources.py` 即可重新下载到 `source_data/`。

## 怎么用

1. 在浏览器打开 `cet4-wordflow.html`（双击即可，离线可用）。
2. 左侧栏（手机在顶部）的「当前词库」下拉切换词库：四级 4,994 / 六级 6,036 / 考研 5,361 / 雅思 6,534 / 托福 12,208 / 专四 4,340 / 专八 12,410 词。
3. 「今日学习」里点「开始学习」：看例句、听发音、把鼠标移到例句单词上会高亮，点击弹出音标、词性释义、词形、所属词库与来源；再按 `1–4` 评分安排下次复习。
4. 「复习」清到期词，再学新词；「词库」可按中英文/释义搜索、筛选未学/学习中/已掌握/生词本；「测验」按当前词库出 10 道四选一；「统计」按当前词库统计掌握度、阶段分布和易错词。
5. 「设置」可调每日新词/复习上限、新词顺序、自动朗读、切换词库，并导出/导入学习进度 JSON（含当前词库选择）。

## 核心交互

- **例句点词**：例句里每个英文单词都是按钮，悬停高亮「点击查词」，点击弹出查词浮层。词形变化（`studies → study`）自动回到原形并说明。
- **多词库分级着色**：当前词库词（墨绿实线）、四级基础词（灰绿）、其他词库词（橙色点线，浮层会写明「其他词库」及收录词库列表）、拓展词（浅橙）。
- **例句用词控制**：例句按当前词库优先级筛选，四级例句优先用四级词；高级词库例句会包含四级基础词，全库 98.74% 的例句 token 在总词表内。
- **间隔重复**：8 个记忆阶段，间隔 1 / 2 / 4 / 7 / 15 / 30 / 60 天；阶段 ≥ L5 视为已掌握。同一单词在不同词库共享学习进度。
- **复习模式**：目标词先遮住，按空格或点「显示答案」后才显示释义、译文与搭配。
- **快捷键**：`Space` 显示答案、`1–4` 评分、`S` 发音、`F` 收藏、`Esc` 关闭/退出；测验中 `A–D` 或 `1–4` 选择、`Enter` 下一题。
- **发音方式**：项目不内置音频文件，也不请求在线 TTS；使用浏览器原生 `speechSynthesis`，并优先选择系统本地英文语音（`localService`），只有系统没有本地英文语音时才回退浏览器默认语音。

## 数据说明

- **词表**：`kajweb/dict` 各考试词书 ∪ `skywind3000/ECDICT` 对应标签（`cet4` / `cet6` / `ky` / `ielts` / `toefl`）合并去重，全局去重后 17,870 词（其中 1,189 词来自 ECDICT 补充）；专四/专八以 kajweb 词书为主。
- **例句来源**：词典例句 13,858、考试真题/语段例句 405、语段片段 1,407、自动拼写例句 2,176、模板例句 24；缺失 0 条。不选词条时最多从每词 140 条候选句中评分挑选，避免高级词库污染低阶例句。
- **参考项目与许可**：`kajweb/dict`（仓库未声明许可证，README 注明抓取自 X 道背单词）、`skywind3000/ECDICT`（MIT）；字体走 `miaoda.feishu.cn` 自托管镜像，加载失败自动回退系统字体。参考文档与许可证原文见 `docs/references/参考项目与第三方资源.md`。

## 本地开发与重建

```powershell
python scripts/fetch_sources.py # 首次克隆后下载原始词书与 ECDICT 到 source_data/（约 280 MB）
python scripts/build_data.py    # 解压/合并 source_data → data/wordflow_data.json（约 60 秒）
python scripts/build_app.py     # 把 data/wordflow_data.json 内联进 scripts/app_template.html → cet4-wordflow.html
node scripts/e2e_test.js        # Edge headless + CDP 端到端测试（83 项）
```

- `scripts/app_template.html`：单文件应用模板（HTML + CSS + 原生 JS，hash 路由）。
- `scripts/build_data.py`：7 套词库定义、例句评分、覆盖率统计与 JSON 输出。
- `scripts/build_app.py`：把数据内联进模板生成成品单文件。
- `data/wordflow_data.json`：多词库数据（约 7.3 MB）。
- `cet4-wordflow.html`：可直接离线打开的成品（文件名沿用旧名，内容为多词库版）。
- `source_data/`：下载的词书 zip 与解压后的 JSON、ECDICT 词表（重建时使用）。