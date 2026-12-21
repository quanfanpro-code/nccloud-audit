// 仅模拟业务页和浏览器返回，不访问系统，不生成工作簿。
const assert=require('node:assert/strict');
const fs=require('node:fs');
const run=eval('('+fs.readFileSync(require.resolve('../scripts/专项操作.js'),'utf8')+')');
const home='https://site/nccloud/resources/workbench/public/common/main/index.html#/';
global.location=new URL(home);
const element=(innerText,click,value)=>({innerText,click,value,offsetWidth:1,getClientRects:()=>[1]});
async function verify(table,kind,fail=false){
  const asset=kind==='资产',tab=kind==='报表'?'1.3现金流量表':null,cash=kind==='现金';
  const req={table,home,book:'甲公司',app:tab?'报表数据查询':table,module:asset?'固定资产':tab?'集团报表':'总账',
    period:['2026-11','2026-11'],dates:['2026-11-01','2026-11-30'],ticket:'本次',tab,cash,
    selected:{code:'01',name:'甲公司-基准账簿',org:'甲公司'}};
  let calls=0;
  const path=asset?'report/widget/lightreport_ajaxexport.do':tab?'epm/datacenter/exportExcel.do':'gl/accountrep/directprint.do';
  class Form{
    method='post';action='https://site/nccloud/'+path;
    submit(){throw Error('未接收所需表单')}
  }
  const original=Form.prototype.submit;
  const w={HTMLFormElement:Form,FormData:class extends URLSearchParams{
    constructor(){super({目标:table})}
  },URLSearchParams,FileReader:class{
    readAsDataURL(){this.result='data:;base64,UEs=';this.onload()}
  },fetch:async(url,options)=>{
    calls++;assert.equal(url,'https://site/nccloud/'+path);
    assert.equal(options.method,'POST');assert.equal(options.body.get('目标'),table);
    if(asset)assert.equal(options.headers['Content-Type'],'application/x-www-form-urlencoded');
    return {status:200,headers:new Headers({'content-disposition':fail?'inline':'attachment; filename=test.xlsx'}),blob:async()=>new Blob(['PK'])}
  }};
  const sender=()=>new Form().submit();
  const els={
    'input':['甲公司-基准账簿',(cash?req.dates:req.period).join('--')].map(v=>element('',null,v)),
    '.refer-input':['标准财务报表','2026会计期间','11会计月','人民币'].map(v=>element('',null,v)),
    '.u-tree-node-selected':[element('01 甲公司')],'.sheet-item.active':[element('个别报表数')],
    'li.report-sheet.is-active':[element(tab)],'button':cash?[element('直接输出',sender)]:[],
    '.nc-btnarea-print-icon':[element('',()=>{})],'.nc-button_area-print-icon,.nc-btnarea-print-icon':[element('',()=>{})],
    'li[btn-code=directprint] .btn-item-left':[element('直接输出',sender)],
    '.btn-item-left':[element(tab?'导出当前':'输出xlsx文件',sender)]
  };
  const d={defaultView:w,body:{innerText:'甲公司-基准账簿 2026-11 2026年11月 分配金额 任务状态：编制中'},querySelectorAll:s=>els[s]||[]};
  global.document={title:req.app,querySelector:s=>s==='iframe'?{contentDocument:d}:null};
  const step=(step,p)=>run({...req,step,...p});
  const sent=await step('专项导出');
  assert.equal(sent.sent,true,sent.error);
  assert.equal(original,Form.prototype.submit);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(calls,1);
  assert.match((await step('专项进度',{ticket:'旧任务'})).error,/标识/);
  const r=await step('专项进度');
  if(fail){assert.match(r.error,/附件/);return}
  assert.deepEqual(r,{length:2,size:4});
  assert.equal((await step('专项分块',{offset:0})).data,'UEs=');
  if(tab){
    els['.sheet-item.active']=[element('初始个别报表数')];
    assert.match((await step('专项导出')).error,/报表数/);assert.equal(calls,1)
  }
}
(async()=>{
  await verify('现金流量表','报表');
  await verify('现金流量明细查询','现金');
  await verify('辅助余额表','总账');
  await verify('折旧汇总表','资产');
  await verify('折旧汇总表','资产',true);
  console.log('四类输出动作、单次提交、表单恢复、旧任务隔离、错误报表数和非附件拒收通过')
})().catch(e=>{console.error(e);process.exitCode=1});
