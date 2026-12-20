# 遗珠设计模板库（四端 × 5 套）

> 2026-12-19 建立。Token 提炼自各大厂开源设计系统的**真实源码**
> （npm tarball 拉取，参考文件在 `ui-lib-refs/`），不是凭印象编的色值。

## 库结构

```
ui-styles/
  index.json          # 全部模板索引（含来源仓库、文件路径、风格说明）
  web/                # 网页端（桌面浏览器）
  app/                # 移动 APP（H5）
  miniprogram/        # 微信小程序
  wechat/             # 公众号 H5
```

每套模板 = 一个 `.css` 文件，内容是 `:root.<模板id> { CSS 变量 }`，
变量契约与遗珠前端完全一致（bg/panel/panel2/text/text2/accent/accent-weak/line/radius/on-accent）。

## 模板清单

### 网页端 web/
| 模板 | 来源 | 特征 |
|---|---|---|
| antd-blue | ant-design (100k★) | 企业蓝 #1677ff，中性灰阶，6px 圆角 |
| semi-fresh | DouyinFE/semi-design (10k★) | 亮蓝 #0064fa，10px 大圆角 |
| arco-green | arco-design (5.7k★) | 极光绿 #00b42a，冷灰阶 |
| element-warm | element-plus (53k★) | 经典蓝 #409eff，4px 锐利圆角 |
| fluent-soft | microsoft/fluentui (20k★) | 微软蓝 #0078d4，暖灰底 |

### 移动 APP app/
| 模板 | 来源 | 特征 |
|---|---|---|
| vant-blue | youzan/vant (24k★) | 电商蓝 #1989fa |
| nutui-red | jdf2e/nutui (6.5k★) | 京东红 #fa2c19 渐变 |
| antd-mobile-c | antd-mobile (12k★) | 蚂蚁蓝 #1677ff，12px 大圆角 |
| cube-orange | didi/cube-ui (9k★) | 滴滴橙 #fc9153 |
| uni-green | dcloudio/uni-app (41k★) | 微信绿 #07c160 |

### 微信小程序 miniprogram/
| 模板 | 来源 | 特征 |
|---|---|---|
| weui-classic | Tencent/weui (27k★，微信官方) | 分组列表 #ededed，微信绿 |
| weui-dark | weui 官方 dark | 微信暗色模式官方值 |
| tdesign-brand | Tencent/tdesign (4k★) | 品牌蓝 #0052d9 |
| gov-blue | tdesign 政务实践 | 沉稳蓝 #2f6bff |
| care-brand | weui care-light（官方无障碍色） | 高对比品牌绿 #018942 |

### 公众号 H5 wechat/
| 模板 | 来源 | 特征 |
|---|---|---|
| mp-article | 微信排版规范 | 文章内链蓝 #576b95 |
| mp-menu | 公众号菜单规范 | 菜单绿 #1aad19 |
| mp-pay | WeChat Pay 规范 | 支付绿 #09bb07 |
| mp-redpacket | 微信红包视觉 | 官方新红 #fa5151 |
| mp-corp | 企业微信 | 企微蓝 #0082ef |

## 用法

```python
# 后端/前端按需加载某个模板
import json
idx = json.load(open('ui-styles/index.json'))
tpl = idx['web']['sets'][0]  # antd-blue
# 把 css 内容注入 <html class="antd-blue"> 或 :root 变量覆盖即可
```

前端应用方式：把模板 css 挂到 index.html 的 `<link>`，或构建时合并进主题包。
`legacybridge-ui-theme` 技能记载了现有两套主题（简洁绿/科技暗）如何用同一批变量名——
新模板沿用同一契约，可直接叠加夜间开关。

## 来源参考文件（ui-lib-refs/）

| 文件 | 来源 |
|---|---|
| vant-vars.css | vant npm 包 es/style/css-variables.css（原样）|
| weui-vars-light/dark.less | weui npm 包 care 主题 less（原样）|
| tdesign-vars.less | tdesign-vue-next npm 包 _variables.less（原样）|
| nutui-vars.scss | @nutui/nutui variables.scss（原样，60KB 全量）|
| semi-vars.ts | semi-ui semi-global.ts |
| antd-mobile-vars.css | antd-mobile css-vars-patch.css |

## 再生方式

`python scripts/gen_ui_styles.py`（幂等，随时可加新模板进去重新生成）
