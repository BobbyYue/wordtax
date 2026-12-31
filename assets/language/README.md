# 内置语言数据

运行时读取 `config/general-language-resources.json` 中的版本、来源、许可、文件和 SHA-256，不在线更新。

| 资源 | 取得与加工 | 许可和用途 |
| --- | --- | --- |
| NGSL 1.2 | [官方研究 CSV](https://www.newgeneralservicelist.com/s/NGSL_12_lemmatized_for_research.csv) 与[补充 CSV](https://www.newgeneralservicelist.com/s/SUP_lemmatized.csv)，2026-11-02 下载；合并已列词形与补充词、大小写归一化去重为 10,296 个查表项 | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)，Charles Browne、Brent Culligan、Joseph Phillips；见 `NGSL-NOTICE.txt`。此衍生词表沿用许可；不等同 Oxford 5000 或 2,809 个词头 |
| NLTK 英文感知机 | [NLTK 数据索引](https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/index.xml) 登记的 [JSON 模型 ZIP](https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/taggers/averaged_perceptron_tagger_eng.zip)，2026-11-04 下载；原包未修改，SHA 与索引相同 | 上游登记 MIT，附上游 `NLTK-MODEL-LICENSE.txt`；包内只读取 JSON 权重、词典与标签，运行依赖 nltk 3.9.2 |
| CMUdict 美式英语发音 | 从 [cmudict 1.1.3 wheel](https://pypi.org/project/cmudict/1.1.3/#files) 取原始字典，2026-11-04 下载；仅 gzip 压缩，不改词条。wheel SHA-256 为 `e4d421341bf9fa774bcded8e7d6c5d73a1bf8f88edbe129207713850abac4995` | 附数据自己的 `CMUDICT-LICENSE.txt`；未打包 Python wrapper。词典只供音节计算；无记录或有不同音节数的读音不猜 |

字表映射另见 `assets/hanzi`。Jieba 与 wordfreq 由用户环境安装，数据和许可随上游分发，不在此重发布。POS 英文 IN/TO 包括非介词用法，作为候选代理；中文和英文分母混合时显示所用分词和映射，不当通用写作阈值。
