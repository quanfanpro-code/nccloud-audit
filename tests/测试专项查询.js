const assert = require('node:assert/strict');
const fs = require('node:fs');
const run = eval('(' + fs.readFileSync(require.resolve('../scripts/专项操作.js'), 'utf8') + ')');
const home = 'https://site/nccloud/resources/workbench/public/common/main/index.html#/';
global.location = new URL(home);

class Element {
  constructor(innerText = '', value = '', placeholder = '') {
    this.innerText = innerText;
    this.value = value;
    this.placeholder = placeholder;
    this.disabled = false;
    this.offsetWidth = 1;
    this.classes = new Set();
    this.classList = { contains: name => this.classes.has(name) };
  }
  getClientRects() { return [1]; }
  dispatchEvent() {}
  click() {}
  closest(selector) {
    if (selector === '.refer-wrapper') return { querySelector: () => this.icon };
    if (selector === 'li') return { querySelector: () => this.checkbox };
    return null;
  }
}

class Input extends Element {
  get value() { return this._value || ''; }
  set value(value) { this._value = value; }
}

async function verify(withFilters) {
  let queryClicks = 0;
  const book = new Input('', '01甲公司', '财务核算账簿');
  const bookSearch = new Input('', '', '账簿编码/账簿名称');
  const start = new Input('', '2026-11', '会计期间');
  const end = new Input('', '2026-11', '会计期间');
  const subject = new Input('', '1002 银行存款', '会计科目');
  const subjectSearch = new Input('', '', '搜索会计科目');
  const inputs = [book, bookSearch, start, end, subject, subjectSearch];
  book.icon = new Element();
  subject.icon = new Element();
  const bookNode = new Element('01 甲公司');
  bookNode.checkbox = new Element();
  bookNode.checkbox.classes.add('u-tree-checkbox');
  bookNode.checkbox.click = () => bookNode.checkbox.classes.add('u-tree-checkbox-checked');
  const subjectNode = new Element('1002 银行存款');
  const ok = new Element('确定');
  const query = new Element('查询');
  query.click = () => { queryClicks++; };
  const dimension = new Element('银行账户');
  const filters = ['未记账凭证', '所有末级'].map(name => {
    const element = new Element(name);
    element.classes.add('u-checkbox');
    element.click = () => element.classes.add('is-checked');
    return element;
  });
  const w = {
    HTMLInputElement: Input,
    Event: class { constructor(type) { this.type = type; } },
  };
  const d = {
    defaultView: w,
    body: { innerText: '查询条件 查看已选 01 甲公司 1002 银行存款 银行账户' },
    querySelectorAll(selector) {
      const selected = filters.filter(x => x.classes.has('is-checked'));
      const elements = {
        input: inputs,
        '.refer-input': [book, start, end, subject],
        '.u-tree-title': [bookNode, subjectNode],
        button: [ok],
        '.searchBtn button': [query],
        'tr .u-select-selection': [dimension],
        'label.u-checkbox': withFilters ? filters : [],
        'label.is-checked': withFilters ? selected : [],
        'label.is-checked,.u-select-selection-selected-value': withFilters ? selected : [],
        '.u-loading-backdrop': [],
      };
      return elements[selector] || [];
    },
  };
  global.document = {
    title: '科目辅助余额表',
    querySelector(selector) {
      if (selector === 'iframe') return { contentDocument: d };
      return null;
    },
  };
  const result = await run({
    step: '专项查询', home, book: '甲公司', app: '科目辅助余额表', module: '总账',
    table: '科目辅助余额表', period: ['2026-11', '2026-11'], tab: null, cash: false,
    single: false, dates: ['2026-11-01', '2026-11-30'], subject: '1002', account: '', ticket: '测试',
  });
  return { result, queryClicks };
}

(async () => {
  const normal = await verify(true);
  assert.equal(normal.result.error, undefined);
  assert.equal(normal.queryClicks, 1);
  assert(normal.result.filters.includes('未记账凭证'));
  assert(normal.result.filters.includes('所有末级'));
  const missing = await verify(false);
  assert.match(missing.result.error || '', /未记账凭证|所有末级/);
  assert.equal(missing.queryClicks, 0);
  console.log('专项必要筛选存在时生效、缺失时停止通过');
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
