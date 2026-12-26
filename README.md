# 衣映第五版　卖衣服的店主工作台

仓库：https://github.com/fanjianyi37-gif/yiying-v5

先看 `docs/先看这里.md`、`docs/进度.md`、`docs/未完成.md`。

[产品定位、当前卡点与下一步建议](docs/产品定位与试店验证/README.md) · [27 项验收核查](docs/产品定位与试店验证/27项验收核查.csv) · [两周试店卡 PDF](docs/产品定位与试店验证/衣映两周试店卡.pdf)

这份分析对应 2026 年 12 月 26 日的 `ccad426`。试店方案尚未在真实门店执行。

打开后先问：今天卖哪件衣服。一件衣服就是一个项目。素材、补拍、成片都在这一页。

旧的账号工作台、单品工作台、细节片场还在，只是不再当首页：

- 店主首页：http://127.0.0.1:18631/
- 旧账号工作台：http://127.0.0.1:18631/accounts
- 旧单品工作台：http://127.0.0.1:18631/products
- 旧细节片场：http://127.0.0.1:18631/details

软件不替店主发到任何平台。数字人如果做，也只能讲解，衣服必须切实拍。

## 本机运行

需要 Python 3.11、ffmpeg、ffprobe。资料目录必须独立。

```sh
export YIYING_HOME="$(mktemp -d)"
export YIYING_PORT=18631
export YIYING_NO_MODEL=1
python -B launcher.py serve
```

## 这一版按什么顺序改

见仓库 `docs/制作清单.md`。第 0 步收口，第 1 到第 5 步走通出片，第 6 步才考虑数字人副功能。
