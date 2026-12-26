/* Shared language switch for the integrated DeskBot workbench. */
(function (root) {
  'use strict';

  const storageKey = 'deskbot-workbench-language';
  const translations = {
    '工作区': 'Workspace',
    '总览': 'Overview',
    '表达编排': 'Expression graph',
    '素材库': 'Library',
    '我的角色': 'My roles',
    '角色编辑': 'Role editor',
    '外壳': 'Shells',
    '采样工具': 'Capture lab',
    'CSI 实验': 'CSI lab',
    '设备连接': 'Device connection',
    '发布': 'Publish',
    '创作空间': 'Creation',
    '我的桌宠工作区': 'My DeskBot workspace',
    '角色与外壳': 'Roles & shells',
    '桌宠本体': 'DeskBot device',
    '已保存的版本记录': 'Saved version record',
    '连接后查看版本': 'Connect to view version',
    '双角色包': 'Two role packages',
    '查看设备与开发进度': 'View device and development status',
    '本地工作台': 'Local workbench',
    '预览与编辑在本机进行': 'Preview and editing stay on this computer',
    '身体感知 → 角色 → 表达 → 资源 → 表现': 'Sensing → role → expression → resources → performance',
    '切换深浅主题': 'Toggle light and dark theme',
    '切换语言': 'Switch language',
    '选择电脑角色': 'Choose computer role',
    '本地草稿': 'Local draft',
    '导入': 'Import',
    '导出草稿': 'Export draft',
    '导出': 'Export',
    '导入审计报告': 'Import audit report',
    '关闭': 'Close',
    '素材选择': 'Choose asset',
    '选择动画': 'Choose animation',
    '表达工作台': 'Expression workbench',
    '让角色的表达，连成一体。': 'Make the role express one coherent character.',
    '预览表情、调整镜像与过渡，再打包发布。': 'Preview expressions, adjust mirroring and transitions, then package and publish.',
    'PUBLISH': 'PUBLISH',
    '把创作，带到桌宠。': 'Bring the creation to DeskBot.',
    '查看生成结果、资源余量和可下载的角色包。': 'Review the build result, remaining capacity and downloadable role package.',
    '高清分层表情': 'High-resolution layered expressions',
    '当前圆屏使用下方的分层资源。选择表情，可预览完整动作、途中切换与收尾。': 'The round display uses the layered resources below. Choose an expression to preview entry, live switching and exit.',
    '打开完整预览与镜像选项 →': 'Open full preview and mirror options →',
    '高清分层角色包': 'High-resolution layered role package',
    '角色包与当前分层播放器配套。镜像可在预览中调整并导出，重新打包后安装生效。': 'The package matches the layered player. Adjust and export mirroring in the preview, then repackage and install.',
    '预览与镜像选项 →': 'Preview and mirror options →',
    '下载当前资源包': 'Download current resource package',
    '选一个角色，看它如何表达。': 'Choose a role and see how it expresses itself.',
    '角色资料': 'Role details',
    '显示名称': 'Display name',
    '声音': 'Voice',
    '外壳绑定': 'Shell binding',
    '保存位置': 'Saved in',
    '当前浏览器 · 本地草稿': 'This browser · local draft',
    '后续接入客户端确认': 'Client confirmation is next',
    '从表情开始定义这个角色': 'Define this role through expressions',
    '每个语义对应一个动画。用节点编排查看它的入口、圆屏效果和独立动作分支。': 'Each semantic maps to an animation. Use the graph to inspect its entry, round-display result and action branch.',
    '编辑角色表达': 'Edit role expressions',
    '开始创作': 'Start creating',
    '试着换一种表情': 'Try a different expression',
    '当前表达方案': 'Current expression plan',
    '切换': 'Switch',
    '示例角色 · 本地草稿': 'Example role · local draft',
    '沿用设备表达，可从这里开始修改': 'Using the device expression set. Start editing here.',
    '设备资源快照': 'Device resource snapshot',
    '当前角色草稿': 'Current role draft',
    '已准备的新表情': 'Prepared expressions',
    '害羞 · 单眼镜像': 'Embarrassed · one-eye mirror',
    '待上机': 'Ready to install',
    '沿用当前映射': 'Using current mapping',
    '表达角色': 'Expression role',
    '完成': 'Done',
    '取消': 'Cancel',
    '保存': 'Save',
    '重试': 'Retry',
    '重置': 'Reset',
    '播放': 'Play',
    '暂停': 'Pause',
    '继续': 'Resume',
    '下一步': 'Next',
    '上一步': 'Back',
    '返回主页': 'Back to home',
    '设备实时目录': 'Live device directory',
    '读取实时目录': 'Read live directory',
    '等待会话': 'Waiting for session',
    '先启用状态查询': 'Enable status query first',
    '连接 USB 后，在上方启用设备状态查询。': 'Connect USB, then enable device status above.',
    '完整读取后显示。': 'Shown after the full read.',
    '等待完整目录': 'Waiting for complete directory',
    '等待查询': 'Waiting for query',
    'USB 已断开，实时目录已清空。': 'USB disconnected. The live directory was cleared.',
    '等待桌宠身份更新。': 'Waiting for the device identity.',
    '设备会话已结束，请重新启用状态查询。': 'The device session ended. Enable status query again.',
    '角色': 'Role',
    '平静': 'Neutral',
    '开心': 'Happy',
    '难过': 'Sad',
    '害羞': 'Embarrassed',
    '困惑': 'Confused',
    '困倦': 'Sleepy',
    '疲惫': 'Tired',
    '惊讶': 'Surprised',
    '聆听': 'Listening',
    '进食': 'Eating',
    '木鱼': 'Woodfish',
    '备忘录': 'Memo',
    '闹钟': 'Alarm',
    '番茄钟': 'Pomodoro',
    '总览与创作': 'Overview and creation',
    '选择一个表情开始编辑': 'Choose an expression to start editing',
    '共用节点': 'Shared node',
    '资源节点': 'Resource node',
    '动作节点': 'Action node',
    '镜像': 'Mirror',
    '不镜像': 'No mirror',
    '自动': 'Automatic',
    '手动': 'Manual',
    '保存并发布': 'Save and publish',
    '生成角色包': 'Build role package',
    '重新连接': 'Reconnect',
    '下载审计报告': 'Download audit report',
    '导出交接清单': 'Export handoff checklist',
    '连接设置': 'Connection settings',
    '设备状态': 'Device status',
    '更新地址': 'Update address',
    '保存地址': 'Save address',
    '已连接': 'Connected',
    '未连接': 'Disconnected',
    '等待连接': 'Waiting for connection',
    '工作台': 'Workbench',
    '电脑端': 'Computer',
    '实机': 'Device',
    '当前版本': 'Current version',
    '查看': 'View',
    '详情': 'Details',
    '版本记录': 'Version record',
    '更新中': 'Updating',
    '已保存': 'Saved',
    '未保存': 'Unsaved',
    '没有找到匹配的表情': 'No matching expressions',
    '全部': 'All',
    '附带动作': 'With action',
    '纯表情': 'Expression only',
    '聆听状态': 'Listening state',
  };

  const reverse = Object.fromEntries(Object.entries(translations).map(([zh, en]) => [en, zh]));
  const patterns = [
    [/^(\d+) 个条目 · 点击查看$/, '$1 items · click to inspect'],
    [/^(\d+) 个条目$/, '$1 items'],
    [/^当前设备有 (\d+) 个条目$/, 'The device has $1 entries'],
    [/^已保存 (\d+) 条$/, '$1 saved'],
    [/^已完成 (\d+) 项$/, '$1 completed'],
    [/^剩余 (\d+) B$/, '$1 B remaining'],
  ];
  const reversePatterns = patterns.map(([re, replacement]) => {
    const source = re.source.replace(' 个条目', ' items').replace(' 条', ' saved').replace(' 项', ' completed').replace(' B', ' B');
    return [new RegExp(source), replacement];
  });
  let language = 'zh-CN';
  let applying = false;

  function normalize(value) {
    return String(value).replace(/\s+/g, ' ').trim();
  }

  function convert(value, target) {
    const trimmed = normalize(value);
    if (!trimmed) return value;
    const table = target === 'en' ? translations : reverse;
    if (table[trimmed]) return value.replace(trimmed, table[trimmed]);
    const list = target === 'en' ? patterns : reversePatterns;
    for (const [pattern, replacement] of list) {
      if (pattern.test(trimmed)) return value.replace(trimmed, trimmed.replace(pattern, replacement));
    }
    return value;
  }

  function translateAttributes(element, target) {
    for (const attribute of ['aria-label', 'title', 'placeholder']) {
      if (element.hasAttribute(attribute)) {
        const value = element.getAttribute(attribute);
        const translated = convert(value, target);
        if (translated !== value) element.setAttribute(attribute, translated);
      }
    }
  }

  function translate(rootNode, target) {
    if (!rootNode || applying) return;
    applying = true;
    const walker = document.createTreeWalker(rootNode, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const parent = node.parentElement;
      if (parent && !['SCRIPT', 'STYLE', 'CODE', 'PRE'].includes(parent.tagName)) nodes.push(node);
    }
    nodes.forEach(node => {
      const translated = convert(node.nodeValue, target);
      if (translated !== node.nodeValue) node.nodeValue = translated;
    });
    if (rootNode.nodeType === Node.ELEMENT_NODE) {
      translateAttributes(rootNode, target);
      rootNode.querySelectorAll('*').forEach(element => translateAttributes(element, target));
    }
    applying = false;
  }

  function updateToggle(button) {
    button.textContent = language === 'zh-CN' ? 'EN' : '中';
    button.setAttribute('aria-label', language === 'zh-CN' ? 'Switch to English' : '切换到中文');
    button.title = language === 'zh-CN' ? 'Switch to English' : '切换到中文';
    button.dataset.language = language;
  }

  function broadcastLanguage() {
    const target = language;
    document.querySelectorAll('iframe').forEach(frame => {
      try {
        frame.contentWindow?.postMessage({type: 'deskbot-language', language: target}, '*');
      } catch (_) {
        // The frame may still be loading. Its load handler will retry.
      }
      if (!frame.dataset.deskbotLanguageBound) {
        frame.dataset.deskbotLanguageBound = 'true';
        frame.addEventListener('load', () => {
          try {
            frame.contentWindow?.postMessage({type: 'deskbot-language', language: language}, '*');
          } catch (_) {}
        });
      }
    });
  }

  function addToggle() {
    const actions = document.querySelector('.top-actions');
    if (!actions || document.getElementById('language-toggle')) return;
    const button = document.createElement('button');
    button.id = 'language-toggle';
    button.className = 'button button-small language-toggle';
    button.type = 'button';
    button.addEventListener('click', () => {
      language = language === 'zh-CN' ? 'en-US' : 'zh-CN';
      localStorage.setItem(storageKey, language);
      document.documentElement.lang = language;
      translate(document.body, language === 'en-US' ? 'en' : 'zh');
      updateToggle(button);
      broadcastLanguage();
    });
    actions.insertBefore(button, actions.firstChild);
    updateToggle(button);
  }

  function init() {
    language = localStorage.getItem(storageKey) || 'zh-CN';
    document.documentElement.lang = language;
    addToggle();
    translate(document.body, language === 'en-US' ? 'en' : 'zh');
    broadcastLanguage();
    const observer = new MutationObserver(records => {
      if (applying) return;
      for (const record of records) {
        record.addedNodes.forEach(node => {
          if (node.nodeType === Node.ELEMENT_NODE || node.nodeType === Node.TEXT_NODE) {
            translate(node, language === 'en-US' ? 'en' : 'zh');
            if (node.nodeType === Node.ELEMENT_NODE && node.tagName === 'IFRAME') {
              broadcastLanguage();
            }
          }
        });
      }
    });
    observer.observe(document.body, {childList: true, subtree: true});
  }

  root.DeskBotWorkbenchI18n = Object.freeze({init, translate, getLanguage: () => language});
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, {once: true});
  else init();
})(window);
