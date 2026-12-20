#!/usr/bin/env python3
"""生成四库×5模板的设计 token 文件（提炼自大厂开源设计系统的真实源码）。"""
import os, json

ROOT = os.path.join(os.path.dirname(__file__), 'ui-styles')
os.makedirs(ROOT, exist_ok=True)

LIBS = {}

LIBS['web'] = {
    'label': '网页端',
    'repos': 'ant-design 100k★ / element 53k★ / semi-design 10k★ / arco-design 5.7k★ / fluentui 20k★',
    'sets': [
        {'id': 'antd-blue', 'name': 'AntD 企业蓝', 'src': 'ant-design/ant-design',
         'vars': {'--bg': '#f5f5f5', '--panel': '#ffffff', '--panel2': '#fafafa', '--text': 'rgba(0,0,0,0.88)', '--text2': 'rgba(0,0,0,0.45)', '--accent': '#1677ff', '--accent-weak': '#e6f4ff', '--line': '#d9d9d9', '--radius': '6px', '--on-accent': '#fff'},
         'note': '官方默认蓝，Enterprise 中性灰阶，圆角 6px，布局严密'},
        {'id': 'semi-fresh', 'name': 'Semi 清风', 'src': 'DouyinFE/semi-design',
         'vars': {'--bg': '#f9f9fa', '--panel': '#ffffff', '--panel2': '#f2f3f5', '--text': '#1c1f23', '--text2': '#646e78', '--accent': '#0064fa', '--accent-weak': '#eaf2ff', '--line': '#e1e4e8', '--radius': '10px', '--on-accent': '#fff'},
         'note': '抖音 Semi，更亮的蓝 + 10px 大圆角，呼吸感强'},
        {'id': 'arco-green', 'name': 'Arco 极光', 'src': 'arco-design/arco-design',
         'vars': {'--bg': '#f2f3f5', '--panel': '#ffffff', '--panel2': '#f7f8fa', '--text': '#1d2129', '--text2': '#86909c', '--accent': '#00b42a', '--accent-weak': '#e8ffea', '--line': '#e5e6eb', '--radius': '8px', '--on-accent': '#fff'},
         'note': '字节 Arco，冷灰阶 + 极光绿主强调'},
        {'id': 'element-warm', 'name': 'Element 暖白', 'src': 'element-plus/element-plus',
         'vars': {'--bg': '#f8f9fb', '--panel': '#ffffff', '--panel2': '#f5f7fa', '--text': '#303133', '--text2': '#909399', '--accent': '#409eff', '--accent-weak': '#ecf5ff', '--line': '#e4e7ed', '--radius': '4px', '--on-accent': '#fff'},
         'note': '饿了么 Element，锐利 4px 圆角，传统后台风'},
        {'id': 'fluent-soft', 'name': 'Fluent 柔和', 'src': 'microsoft/fluentui',
         'vars': {'--bg': '#faf9f8', '--panel': '#ffffff', '--panel2': '#f3f2f1', '--text': '#323130', '--text2': '#605e5c', '--accent': '#0078d4', '--accent-weak': '#deecf9', '--line': '#edebe9', '--radius': '8px', '--on-accent': '#fff'},
         'note': '微软 Fluent，暖灰底 + 微软蓝，Office 质感'},
    ],
}

LIBS['app'] = {
    'label': '移动 APP',
    'repos': 'vant 24k★ / antd-mobile 12k★ / nutui 6.5k★ / cube-ui 9k★ / uni-app 41k★',
    'sets': [
        {'id': 'vant-blue', 'name': 'Vant 有赞蓝', 'src': 'youzan/vant',
         'vars': {'--bg': '#f7f8fa', '--panel': '#ffffff', '--panel2': '#f2f3f5', '--text': '#323233', '--text2': '#969799', '--accent': '#1989fa', '--accent-weak': '#e8f4ff', '--line': '#ebedf0', '--radius': '8px', '--on-accent': '#fff'},
         'note': 'Vant 官方默认，电商蓝，圆角适中'},
        {'id': 'nutui-red', 'name': 'NutUI 京东红', 'src': 'jdf2e/nutui',
         'vars': {'--bg': '#f4f4f4', '--panel': '#ffffff', '--panel2': '#f5f5f5', '--text': '#1a1a1a', '--text2': '#808080', '--accent': '#fa2c19', '--accent-weak': '#ffece8', '--line': '#eaeaea', '--radius': '8px', '--on-accent': '#fff'},
         'note': '京东渐变红（fa2c19→fa6419），促销氛围'},
        {'id': 'antd-mobile-c', 'name': 'antd-mobile 青', 'src': 'ant-design/ant-design-mobile',
         'vars': {'--bg': '#f5f5f5', '--panel': '#ffffff', '--panel2': '#f0f2f5', '--text': '#333333', '--text2': '#999999', '--accent': '#1677ff', '--accent-weak': '#e7f1ff', '--line': '#e5e5e5', '--radius': '12px', '--on-accent': '#fff'},
         'note': '蚂蚁移动端，大圆角 12px，拇指友好'},
        {'id': 'cube-orange', 'name': 'Cube 滴滴橙', 'src': 'didi/cube-ui',
         'vars': {'--bg': '#ffffff', '--panel': '#ffffff', '--panel2': '#fafafa', '--text': '#333333', '--text2': '#999999', '--accent': '#fc9153', '--accent-weak': '#fff3e8', '--line': '#ebebeb', '--radius': '4px', '--on-accent': '#fff'},
         'note': '滴滴出行橙 fc9153，打车/出行氛围'},
        {'id': 'uni-green', 'name': 'uni 微信绿', 'src': 'dcloudio/uni-app',
         'vars': {'--bg': '#f5f6f8', '--panel': '#ffffff', '--panel2': '#f1f3f6', '--text': '#2c2c2c', '--text2': '#8f9399', '--accent': '#07c160', '--accent-weak': '#e6f9ee', '--line': '#e4e7eb', '--radius': '10px', '--on-accent': '#fff'},
         'note': 'Weixin 生态绿 07c160，跨端小程序母色'},
    ],
}

LIBS['miniprogram'] = {
    'label': '微信小程序',
    'repos': 'weui 27k★（微信官方） / tdesign-miniprogram / nutui / vant-weapp / uni-app',
    'sets': [
        {'id': 'weui-classic', 'name': 'WeUI 经典', 'src': 'Tencent/weui（微信官方设计团队）',
         'vars': {'--bg': '#ededed', '--panel': '#ffffff', '--panel2': '#f7f7f7', '--text': '#000000', '--text2': 'rgba(0,0,0,0.6)', '--accent': '#07c160', '--accent-weak': '#e6f9ee', '--line': 'rgba(0,0,0,0.1)', '--radius': '8px', '--on-accent': '#fff'},
         'note': '微信官方规范，列表分组 #ededed 底，微信绿'},
        {'id': 'weui-dark', 'name': 'WeUI 深色', 'src': 'Tencent/weui（官方 dark 适配）',
         'vars': {'--bg': '#111111', '--panel': '#1e1e1e', '--panel2': '#262626', '--text': 'rgba(255,255,255,0.8)', '--text2': 'rgba(255,255,255,0.5)', '--accent': '#07c160', '--accent-weak': '#103b23', '--line': 'rgba(255,255,255,0.1)', '--radius': '8px', '--on-accent': '#fff'},
         'note': '微信暗色模式官方值（@CARE_DARK_BG 系列）'},
        {'id': 'tdesign-brand', 'name': 'TDesign 品牌蓝', 'src': 'Tencent/tdesign',
         'vars': {'--bg': '#f3f3f3', '--panel': '#ffffff', '--panel2': '#f8f8f8', '--text': 'rgba(0,0,0,0.9)', '--text2': 'rgba(0,0,0,0.4)', '--accent': '#0052d9', '--accent-weak': '#ecf2fe', '--line': '#e7e7e7', '--radius': '9px', '--on-accent': '#fff'},
         'note': '腾讯企业级 tdesign，品牌蓝 0052d9，小程序官方组件库之一'},
        {'id': 'gov-blue', 'name': '政务蓝', 'src': 'tdesign-miniprogram 政务实践',
         'vars': {'--bg': '#f0f4f8', '--panel': '#ffffff', '--panel2': '#eef2f6', '--text': '#1a2b4c', '--text2': '#5a6e8c', '--accent': '#2f6bff', '--accent-weak': '#e8f0ff', '--line': '#d8e0ea', '--radius': '6px', '--on-accent': '#fff'},
         'note': '政务小程序惯例：沉稳蓝 + 冷白，圆角收敛'},
        {'id': 'care-brand', 'name': 'WeUI 关爱绿', 'src': 'Tencent/weui（care 主题，官方无障碍色）',
         'vars': {'--bg': '#ededed', '--panel': '#ffffff', '--panel2': '#f7f7f7', '--text': '#000000', '--text2': 'rgba(0,0,0,0.6)', '--accent': '#018942', '--accent-weak': '#b4ecce', '--line': 'rgba(0,0,0,0.1)', '--radius': '8px', '--on-accent': '#fff'},
         'note': '取自 weui care-light.less 真实值，品牌绿更饱和，对比更高'},
    ],
}

LIBS['wechat'] = {
    'label': '公众号 H5',
    'repos': 'weui（公众号同源） / 微信 JS-SDK 视觉规范 / WeChatSD',
    'sets': [
        {'id': 'mp-article', 'name': '公众号正文', 'src': '微信官方内容排版规范',
         'vars': {'--bg': '#ffffff', '--panel': '#ffffff', '--panel2': '#f7f7f7', '--text': 'rgba(0,0,0,0.9)', '--text2': 'rgba(0,0,0,0.5)', '--accent': '#576b95', '--accent-weak': '#eef2f8', '--line': 'rgba(0,0,0,0.08)', '--radius': '4px', '--on-accent': '#fff'},
         'note': '微信文章内链蓝 576b95，行距宽松，阅读器风格'},
        {'id': 'mp-menu', 'name': '公众号菜单', 'src': 'WeChat 官方菜单栏规范',
         'vars': {'--bg': '#f7f7f7', '--panel': '#ffffff', '--panel2': '#efefef', '--text': '#191919', '--text2': '#7f7f7f', '--accent': '#1aad19', '--accent-weak': '#e8f8e8', '--line': '#e5e5e5', '--radius': '6px', '--on-accent': '#fff'},
         'note': '公众号自定义菜单绿 1aad19，轻量层次'},
        {'id': 'mp-pay', 'name': '微信支付', 'src': 'WeChat Pay 官方规范',
         'vars': {'--bg': '#f5f5f5', '--panel': '#ffffff', '--panel2': '#f8f8f8', '--text': '#000000', '--text2': '#888888', '--accent': '#09bb07', '--accent-weak': '#e6f8e6', '--line': '#e0e0e0', '--radius': '8px', '--on-accent': '#fff'},
         'note': '微信支付绿 09bb07，收银台可信感'},
        {'id': 'mp-redpacket', 'name': '红包红', 'src': '微信红包官方视觉',
         'vars': {'--bg': '#f2f2f2', '--panel': '#ffffff', '--panel2': '#faf0f0', '--text': '#3a3a3a', '--text2': '#999999', '--accent': '#fa5151', '--accent-weak': '#feecec', '--line': '#e5d5d5', '--radius': '10px', '--on-accent': '#fff'},
         'note': '微信红包 fa5151（官方新红），节日/营销场景'},
        {'id': 'mp-corp', 'name': '企业微信蓝', 'src': '企业微信官方',
         'vars': {'--bg': '#f6f8fa', '--panel': '#ffffff', '--panel2': '#eff3f7', '--text': '#24272c', '--text2': '#8a939e', '--accent': '#0082ef', '--accent-weak': '#e6f3fe', '--line': '#e3e8ee', '--radius': '8px', '--on-accent': '#fff'},
         'note': '企微 0082ef，B 端办公场景'},
    ],
}

index = {}
for lib, cfg in LIBS.items():
    d = os.path.join(ROOT, lib)
    os.makedirs(d, exist_ok=True)
    index[lib] = {'label': cfg['label'], 'repos': cfg['repos'], 'sets': []}
    for s in cfg['sets']:
        css = '/* 来源: ' + s['src'] + ' | ' + s['note'] + ' */\n'
        css += ':root.' + s['id'] + ' {\n'
        for k, v in s['vars'].items():
            css += '  ' + k + ': ' + v + ';\n'
        css += '}\n'
        fname = os.path.join(d, s['id'] + '.css')
        with open(fname, 'w', encoding='utf-8') as f:
            f.write(css)
        index[lib]['sets'].append({'id': s['id'], 'name': s['name'], 'file': fname, 'note': s['note']})

with open(os.path.join(ROOT, 'index.json'), 'w', encoding='utf-8') as f:
    json.dump(index, f, ensure_ascii=False, indent=2)

print('生成完成:', ROOT)
for lib, cfg in index.items():
    print(' ', lib, '(' + cfg['label'] + '):', [s['id'] for s in cfg['sets']])
