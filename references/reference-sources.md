# 指标来源与可计算字表

## 按任务选择，不把全部资料塞进每轮

`config/source-catalog.json`集中登记原始出处、独立替代、短引、用途与不能证明的事项。`prepare --resources resources.json`只加载明确选择的项目，不联网或默认追加评委。专业包收到来源范围和实际来源编号；读者初读包不收到这些资料。完整原件保留在获准的任务目录，可通过`--original`绑定，不打包大型扫描文件到每次运行。

内置短引经过相关页面或原件的实际核对，属于可复用的**有限证据**，不是全文副本。加载成功只证明文件、摘要和必要片段一致；每条判断是否获得支持仍由原有专业检查确认。若原文写的是“Purdue规定”，其他大学的指南只能支持同类规则，不能证明该归属；须在评分中保留原文引用问题，用户授权改稿后才更改署名。

## 方法内置，日常检查不依赖联网

两篇相关原文已于2026-11-02核对。`prepare`根据文体和待评正文，自动把适用方法放入专业检查包并冻结摘要；不需要使用者额外勾选，不访问原网址，也不增加审稿角色、指标或轮次。方法文件缺失或摘要不符会中止准备，不能悄悄跳过。

| 内置方法 | 自动使用时机 | 接入已有检查 |
|---|---|---|
| [英文时间关系](methods/tense.md) | 已排除代码等非正文后，存在连续英文词组；仅为加载提示，具体适用性仍看语境 | 事件清单、`tense`标注与原文依据；语言一致性与事件事实分开 |
| [读者使用结果](methods/reader-outcomes.md) | 功能性文档、工作消息 | 已冻结任务、读者原答、`entry/body/use`及阅读障碍；不发给盲读者 |

**方法告诉评阅者怎样检查，来源证据用于判断文中的某句话是否有依据。** 方法自动加载但不自动进入引用来源清单，不给待评文章的引用自动盖章。需要核对这两处归属时，可通过既有`references`配置明确选择`purdue-verb-tense`或`iso-9241-11-2018`，读取本地已核短引，无须再次联网。超出短引范围的具体引文、新版条款或用户要求实时复核时，再获取所需原文。

ISO只提供可用性概念；将其用于文章试读是本项目的方法适配，不把30秒、评分档位或AI模拟阅读归为ISO条款。文学和创意作品继续使用各自任务，不强套功能性使用结果。

## 汉字：原件供查阅，编号映射供计算

原件使用用户指定的[《通用规范汉字表》Word文件](https://jjb.gdou.edu.cn/__local/9/34/DE/D45D09CF6B8FE05626DE644DACE_3D41F2C3_D5C600.doc?e=.doc)，不是Office预览器页面。该文件前言可识别为文本，字表主体为扫描图；已查看说明页、各级边界及末尾条目，不声称完成逐字OCR核对。第7页说明支持8105字、3500字、6500字及相应用途，内置来源编号为`tgh-2013-explanation`。

可计算数据为`assets/hanzi/tgh-2013.tsv`，取自[Unicode Unihan 17.0.0](https://www.unicode.org/Public/17.0.0/ucd/Unihan.zip)的`kTGH`属性：严格检查2013版序号1–8105连续、无重复字或重复序号。标准版次2013与Unicode数据版本17.0.0分别记录；不用`kTGHZ2013`字典页码，也不声称这些字来自Word文本解析。来源摘要与Unicode许可随包保留。

| builtin | 范围 | 用途 |
|---|---|---|
| `tgh-2013-level1` | 一级3500字 | 常用字范围的诊断参照 |
| `tgh-2013-general` | 一、二级6500字 | 一般用字需要的较宽参照 |
| `tgh-2013-all` | 全表8105字 | 规范表收录情况，不代表都是常用字 |

任务写前明确选择范围和读者，不偷偷把3500字换成8105字来降低表外率。三种范围都是登记的`zh_char`指标，不新增评分维度；表外候选仍须语境复核，不直接扣分。需要同时比较时分别运行诊断，不能把三种分母和比例混成一个结果。

```json
{
  "wordlists": {
    "zh_char": {
      "builtin": "tgh-2013-level1",
      "audience": "本次面向一般职场读者",
      "permission_basis": "本次获准使用公开字表的本地编号映射"
    }
  },
  "references": [
    {"id": "tgh-2013-explanation", "permission_basis": "本次获准使用相关说明页摘录"},
    {"id": "uw-subject-agreement", "permission_basis": "本次英文语法检查使用公开指南短引"},
    {"id": "uw-sentence-fragments", "permission_basis": "本次英文残句检查使用公开指南短引"},
    {"id": "gmu-verb-tense", "permission_basis": "本次英文时态检查使用公开指南短引"},
    {"id": "gbt-government-excerpt", "permission_basis": "本次标点检查使用政府公开条文摘录"},
    {"id": "nist-usability", "permission_basis": "本次读者任务评价使用NIST公开定义短引"}
  ]
}
```

仅中文稿不用加载英文语法资料。原有`path/sha256/version`词表输入、NGSL和中文本地词频继续可用。

更新字表时运行`import_hanzi.py --unihan LOCAL_ZIP --unicode-version ACTUAL_VERSION --sha256 OBSERVED_DIGEST --out-dir NEW_DIR`，再核对、更新登记摘要并跑测试。脚本检查归档摘要、实际版本头和全部编号，不联网、不覆盖旧目录。

## 其他指标的来源覆盖

| 来源编号 | 直接支持的内容 | 使用限制 |
|---|---|---|
| `purdue-verb-tense` | [Purdue时态原页](https://owl.purdue.edu/owl/general_writing/grammar/verb_tenses/verb_tense_consistency.html)的主要时间参照与合理时态切换 | 已核相关正文；不强求全文一种时态，不证明事件真实发生 |
| `iso-9241-11-2018` | [原标准公开预览](https://preview.sist.si/sist-preview/63500/33c267a5a7564f298f02bbd65721a181/ISO-9241-11-2018.pdf)的引言、范围及3.1.1 | 已核第二版相关段落，非全文；项目阈值和AI试读流程不归ISO |
| `purdue-subject-agreement` | [Purdue原页](https://owl.purdue.edu/owl/general_writing/grammar/subject_verb_agreement.html)的英文主谓一致规则 | 本页已核，不推成该网站其他页也已核 |
| `purdue-sentence-fragments` | [Purdue原页](https://owl.purdue.edu/owl/general_writing/mechanics/sentence_fragments.html)的残句与报刊／正式写作差异 | 不把所有文学片段统一判错 |
| `samr-gbt-15834-2011` | [国家标准官方信息](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=22EA6D162E4110E752259661E1A0D0A8)的名称、编号、版次与日期 | 元数据不等于标准全文或项目算法依据 |
| `uw-subject-agreement` | [UW–Madison主谓一致指南](https://writing.wisc.edu/handbook/grammarandstyle/subjectverb/)中的单数主语、插入介词短语等情形 | 不是所有语法规则，也不是Purdue原文 |
| `uw-sentence-fragments` | [UW–Madison常见错误指南](https://writing.wisc.edu/handbook/processandstructure/commonerrors/)中的英文残句 | 不自动判文学省略或标题为病句 |
| `gmu-verb-tense` | [GMU时态指南](https://writingcenter.gmu.edu/writing-resources/grammar-style/the-three-common-tenses-used-in-academic-writing)中的时态用途与合理切换 | 不要求全文同一时态，不核验历史事件真实性 |
| `nist-usability` | [NIST词条](https://csrc.nist.gov/glossary/term/Usability)中的指定用户、目标、情境与有效性、效率、满意度 | 不冒充ISO全文；不为30秒、字数等项目阈值背书 |
| `gbt-government-excerpt` | [政府公开条文](https://www.zhangye.gov.cn/szb/dzdt/zsbx/201811/t20181129_138125.html)中的句号及括号规则 | 转载页有缺段和转录差错，仅对已核条文使用，不当整份标准全文 |
| `gbt-15834-2011` | [教育部托管的标准PDF地址](https://www.moe.gov.cn/ewebeditor/uploadfile/2015/01/13/20150113091548267.pdf) | 当前仅定位，HTTPS转HTTP阻止下载，未内置已核正文。须提供原生工具提取后才能加载 |
| `cged-2020` | [ACL Anthology 论文 §2](https://aclanthology.org/2020.nlptea-1.4.pdf)，可下载原 PDF；中文病句 R/M/S/W 辅助分类 | 二语数据集的方法，不是母语写作通用扣分规范。按 [中文病句检查](methods/chinese-grammar.md) 核语境 |
| `w3c-clreq` | [W3C 中文排版需求](https://www.w3.org/TR/clreq/)，可下载 HTML；中西混排、标点字形及位置 | 独立排版依据，不能代替国标全文、评分阈值或原页行框 |
| `flesch-1948` | [Flesch 原文公开档案件](https://files.eric.ed.gov/fulltext/ED506404.pdf)；词/句与音节/词的英文公式 | 不作为中文公式、阅读理解率或自动改写线 |

词表、发音词典和词性模型不是主张证据。版本、下载出处、校验值和授权见 [内置语言数据](../assets/language/README.md)；词频、词性和音节的运行条件见 [资源准备](measurement.md#资源准备)。

这些是相关规则和概念的依据，不是统计阈值的统一科学认证。中文病句、文学节奏、具体阅读负担仍按任务和语境检查；无需为每次修改强凑同一篇来源。

## 缺来源的一次恢复计划

只针对实际`source_evidence`缺口检索；可读且已核的来源不因“希望更完整”全部重抓。先写清缺的是原件全文、相关章节、可计算条目，还是支持某项判断的证据。一般主题相似资料不能填补引用归属、历史执行或原页测量。

“找完整版本”可按准确标题、作者／机构、版次或文号在公开网络检索原发布方和合法完整材料，逐次记录实际读到的范围。一次计划内先做有目的的定位，再选择候选；候选不符不应把全网结论写成“不存在”。原文仍不可得时用独立权威来源支持同一具体判断，注明原引用仍未核、替代覆盖和未覆盖部分。明确访问拒绝时不寻找同内容镜像绕过。方法已经内置且当前主张未超出已核范围时，无须重新下载整本资料。

1. 以待核的具体判断为单位，优先找同版原件或完整相关段落。核对标题、版次、所需章节和正文内容；有下载文件但所需内容不在其中，仍为缺口。核实层级数量不要求机器读取全部8105个字；算字表外率才要求完整条目。
   先区分“尚未读取”与“已明确拒绝访问”。某一页受限不代表同站其他独立页面也受限；仍可正常读取未尝试的原引用，不重试或改路读取已拒绝的同一内容。
2. 原件不可得时，可检索独立编写的权威依据；优先原发布机构、标准机构、大学写作中心等直接资料。检索是寻找候选，不把搜索摘要或主题相似视为完整支持。恢复计划默认一个原件候选、一个独立替代候选；明确的访问拒绝不找镜像、代理或同内容复制品绕过。
3. 通过公开HTTPS读取器或获准连接器取得材料。`source_fetch.py`保留原始字节、下载摘要、内容类型和时间；Word、PDF、Office压缩包及图片不尝试当文本解码，转交原生读取或OCR。OCR不凭总字数相等就宣布逐字准确。
4. 已有内置短引可直接按id选择。其他已授权正文可在`references`条目提供`path`、`sha256`、与目录一致的`source_url`及`permission_basis`。程序验证正文可读、摘要、身份片段和版次，再作为实际来源冻结。未提供正文的“仅定位”来源显示不可得，不自动换成另一份资料。
5. 专业角色按原来的主张、数字、事件清单逐条核对覆盖与归属。材料可读、引文字面存在、语义支持分别记录；替代仅支持部分内容就只恢复那部分。历史执行记录和实际页面观测不能用一般指南补造。

历史来源不足时，先核对完整原清单及其绑定的全部文件，不把摘选字段误作原记录全量。需要证明“当时读取”时，在获准的对应会话记录中配对读取命令、时间和实际返回；文件存在或安装时间不足以证明读取。数量来自结构化记录时，由原数组、唯一编号或文件集合独立计数并保留输入摘要，可生成可追溯的数字／中文数词对应记录；不从待评文章反抄预期值，也不找无关同字凑匹配。私有历史记录仅绑定本次运行，不收入通用来源目录或公开测试集。

原件未找到但独立依据已找到，报告写明替代了什么；不要写成“原文已核验”。一次计划仍无材料就保留缺测，不新增审稿轮次。改变字表或标准时按影响新建运行；只追加证据且其他条件不变才走同稿续评。
