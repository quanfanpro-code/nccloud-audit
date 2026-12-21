async function 专项操作(req) {
  const delay=ms=>new Promise(r=>setTimeout(r,ms));
  const check=(ok,msg)=>{if(!ok)throw Error(msg)};
  const one=(a,msg)=>{check(a.length===1,msg);return a[0]};
  const wait=async(f,msg)=>{
    for(let i=0;i<42;i++){const x=f();if(x)return x;await delay(230)}
    throw Error(msg)
  };
  const compact=s=>s.replace(/\s/g,'');
  const label=e=>e.innerText.trim();
  const {app,step,table,book,period,tab,cash,dates,ticket,selected,subject}=req;
  const asset=req.module==='固定资产',advanced=['卡片台账','固定资产明细账'].includes(table);
  const auxiliary=table==='辅助余额表'||table==='辅助明细账';
  const [start,end]=period;
  try {
    const home=new URL(req.home);
    if(location.origin!==home.origin||location.pathname!==home.pathname||
       document.querySelector('input[type=password]'))return {login:true};
    if(step==='专项刷新'){
      check(location.hash.startsWith('#/ifr?page='),'没有打开指定菜单');
      setTimeout(()=>location.reload(),180);
      return {ok:true}
    }
    const d=await wait(()=>document.title===app&&document.querySelector('iframe')?.contentDocument?.body&&
      document.querySelector('iframe').contentDocument,'指定业务页未就绪，请核实菜单或登录状态');
    const w=d.defaultView;
    const all=(s,r=d)=>[...r.querySelectorAll(s)].filter(e=>e.getClientRects().length&&e.offsetWidth);
    const text=(s,t)=>all(s).filter(e=>label(e)===t&&!e.disabled);
    const body=()=>d.body.innerText;
    const busy=()=>all('.u-loading-backdrop').length>0;
    const idle=()=>wait(()=>!busy(),'查询条件仍在加载');
    const inputs=()=>all('input').map(e=>e.value);
    const inp=t=>all('input').find(e=>e.placeholder===t);
    const refs=()=>all('.refer-input');
    const trees=()=>all('.u-tree-title');
    const open=x=>{
      const b=x?.closest('.refer-wrapper')?.querySelector('.icon-refer');
      check(b,'未找到参照按钮 '+(x?.placeholder||''));b.click()
    };
    const enter=(x,s)=>{
      Object.getOwnPropertyDescriptor(w.HTMLInputElement.prototype,'value').set.call(x,s);
      x.dispatchEvent(new w.Event('input',{bubbles:true}))
    };
    const ok=()=>{
      const btn=all('button').filter(b=>label(b).startsWith('确定')&&!b.disabled).at(-1);
      check(btn,'未见确定按钮');btn.click()
    };
    const confirm=async key=>{
      await delay(520);
      if(body().includes('查看已选')&&body().split('查看已选').at(-1).includes(key)){
        check(!/已选[:：]（(?:[2-9]|\d{2,})）/.test(body().split('查看已选').at(-1)),'参照选中了多项');
        ok()
      }
      await delay(830);await idle()
    };
    const lookup=async(x,placeholder,key)=>{
      open(x);
      const box=await wait(()=>inp(placeholder),'未见'+placeholder);
      enter(box,key);await delay(1080);await idle()
    };
    const resolve=(key,org=false)=>{
      const rows=trees().map(node=>{
        const raw=label(node);
        let [code,name]=raw.split(/\s+([\s\S]+)/);
        if(!name){
          const pair=raw.match(/^([\dA-Za-z-]+)([^\dA-Za-z-].*)$/);
          if(pair)[,code,name]=pair
        }
        return {node,code,name:name?.trim()}
      }).filter(r=>r.name&&(!org||!r.name.includes('（合并）')));
      const exact=rows.filter(r=>key===r.code||key===r.name);
      const hits=exact.length?exact:rows.filter(r=>r.name.includes(key));
      return one(hits,(org?'财务组织':'账簿')+'未唯一匹配 '+key+' '+hits.slice(0,6).map(r=>r.code).join('、'))
    };
    const orgKey=book.replace(/-基准账簿$/,'').replace(/^([0-9A-Za-z]+)-\d{4}$/,'$1');
    const chooseNode=async r=>{
      const c=r.node.closest('li')?.querySelector('.u-tree-checkbox');
      if(!c?.classList.contains('u-tree-checkbox-checked'))(c||r.node).click();
      await confirm(asset?r.name:r.code)
    };
    const flag=async name=>{
      const x=text('label.u-checkbox',name).at(-1);
      check(x,'未见必要筛选 '+name);
      if(!x.classList.contains('is-checked'))x.click();
      await delay(320);check(text('label.is-checked',name).length,name+'未生效')
    };
    const assetRefs=()=>refs().slice(advanced&&refs().length>=7?4:0);
    const readPeriods=()=>asset?assetRefs().filter(e=>/^\d{4}-\d\d$/.test(e.value)||e.placeholder.includes('会计期间')):refs().slice(1,3);
    async function setPeriods(){
      const want=req.single?[start]:period;
      check(readPeriods().length===want.length,'会计期间控件数量不符');
      for(const [i,p] of want.entries()){
        const field=readPeriods()[i];
        if(field.value===p)continue;
        open(field);
        const rows=()=>all('tr').filter(e=>label(e).startsWith(p)&&/\d{4}-\d\d-\d\d/.test(label(e)));
        await wait(()=>rows().length,'会计期间参照中未显示 '+p);
        one(rows(),'会计期间不唯一').querySelector('td').click();
        await confirm(p)
      }
      check(readPeriods().every((e,i)=>e.value===want[i]),'会计期间未生效')
    }
    async function setDates(){
      if(!inp('开始日期')){inp('开始 ~ 结束').click();await delay(420)}
      for(const date of dates){
        const [y,m,day]=date.split('-').map(Number);
        const cell=()=>all('.rc-calendar-cell').find(x=>x.title===y+'年'+m+'月'+day+'日'&&
            !/last-month|next-month|disabled/.test(x.className));
        for(let i=0;!cell()&&i<100;i++){
          const current=all('.rc-calendar-cell').find(x=>!/(last|next)-month/.test(x.className)&&x.title);
          const t=current?.title.match(/(\d+)年(\d+)月/);
          check(t,'无法确认日期面板');
          const forward=y*12+m>Number(t[1])*12+Number(t[2]);
          const btn=all(forward?'.rc-calendar-next-month-btn':'.rc-calendar-prev-month-btn').at(forward?-1:0);
          check(btn,'日期参照不含 '+date);btn.click();await delay(300)
        }
        check(cell(),'未找到日期 '+date);
        cell().querySelector('div').click();await delay(350)
      }
      if(inp('开始日期')){
        check(inp('开始日期').value===dates[0]&&inp('结束日期').value===dates[1],'现金流量起止日不符');
        all('.rc-calendar-ok-btn')[0].click();await delay(400)
      }
      await flag('包含未记账凭证');
      check(inputs().includes(dates.join(' ~ ')),'现金流量日期未生效')
    }
    const opt=t=>text('li.u-select-dropdown-menu-item',t).at(-1);
    const rows=()=>all('tr.u-table-row');
    async function select(x,t){
      check(x,'未见查询选项 '+t);
      if(label(x)===t)return;
      x.click();(await wait(()=>opt(t),'缺少选项 '+t)).click();await delay(650)
    }
    async function setAsset(){
      if(advanced)return;
      const cell=rows()[0]?.querySelector('td [data-code=query_obj] .template-item-wrapper-inner');
      check(cell,'未见查询对象');
      for(const k of ['mousedown','mouseup','click','dblclick'])
        cell.dispatchEvent(new w.MouseEvent(k,{bubbles:true,cancelable:true,view:w}));
      await delay(550);
      if(!opt('资产类别'))rows()[0].querySelector('td .u-select-selection')?.click();
      (await wait(()=>opt('资产类别'),'不能选择资产类别')).click();
      await delay(480);d.querySelector('.searchBtn')?.parentElement.click();await delay(380);
      const row=label(rows()[0]);
      check(row.includes('资产类别')&&row.includes('表体'),'查询对象或列示位置不符');
      const levels=row.match(/\d+/g);
      if(levels?.length>=2)check(levels.slice(-2).every(x=>x==='1'),'资产类别级次不符')
    }
    async function setSubject(x){
      await lookup(x,'搜索会计科目',subject);
      const item=one(trees().filter(e=>label(e).split(/\s+/)[0]===subject||label(e).match(/^\d+/)?.[0]===subject),'科目未唯一匹配 '+subject);
      const title=label(item).slice(subject.length).trim();
      const c=auxiliary&&item.closest('li').querySelector('.u-tree-checkbox');
      (c||item).click();await delay(auxiliary?1050:1550);
      check(title&&body().split(auxiliary?'已选：':'查看已选').at(-1).includes(title),'科目选择未生效');
      ok();await delay(900);return title
    }
    async function setAccount(org){
      open(inp('银行账户子户'));
      const search=await wait(()=>inp('搜索银行账户子户'),'未见子户参照');
      await delay(650);
      const key=req.account||org;
      enter(search,key);await delay(1000);await idle();
      const matches=()=>all('tr').filter(r=>r.querySelector('td')&&label(r).includes(org)&&label(r).includes(key));
      if(!matches().length){
        const bank=one(trees().filter(x=>label(x).includes(key)),'未匹配唯一银行，请在表名后注明银行或子户名称');
        bank.click();await delay(860);await idle()
      }
      const row=one(matches(),'未唯一确定银行子户，请在表名后注明银行或子户名称');
      const name=all('td',row).map(label).find(s=>s.includes(org)&&s.includes(key));
      check(name,'无法确认子户所属单位');
      row.querySelector('td').click();await delay(600);
      check(body().includes('已选:（1）')||body().includes('已选：（1）'),'未选中唯一子户');
      ok();await delay(840);
      check(refs().some(x=>x.value.includes(name)),'银行子户未生效');return name
    }
    async function setLedger(r){
      let title;
      if(auxiliary){
        for(const [i,t] of ['银行账户','会计科目'].entries())
          await select(rows()[i]?.querySelector('.u-select-selection'),t);
        if(table==='辅助明细账')await select(all('.u-select-selection',rows()[1])[1],'表头');
        title=await setSubject(inp('会计科目'));
        if(table==='辅助明细账')r.account=await setAccount(r.org)
      }else{
        const accounts=()=>all('input').filter(x=>x.placeholder==='会计科目');
        const n=accounts().length;
        check(n>=1&&n<=2,'未见明确的起止科目');
        for(let i=0;i<n;i++){
          if(title&&accounts()[i].value.includes(title))continue;
          title=await setSubject(accounts()[i])
        }
        if(table==='科目辅助余额表')await select(all('tr .u-select-selection')[0],'银行账户')
      }
      for(const t of ['未记账凭证','所有末级'])await flag(t);
      check(refs().some(x=>x.value.includes(title)||x.value===subject),'会计科目未生效');
      if(table!=='三栏式明细账')check(body().includes('银行账户'),'银行账户维度未生效');
      r.subject=subject;r.subjectName=title;
      r.detail=[subject+title,table==='三栏式明细账'?'':r.account||'银行账户'].filter(Boolean).join('_')
    }
    const [year,month]=start.split('-');
    const reportFields=['标准财务报表',year+'会计期间',Number(month)+'会计月','人民币'];
    const normalize=s=>s.replace(/^0([1-9]会计月)$/,'$1');
    const reportValues=()=>refs().slice(0,4).map(x=>normalize(x.value));
    const checkReport=()=>{
      check(reportFields.every((v,i)=>reportValues()[i]===v),'报表任务、期间或币种不符')
    };
    const reportTab=x=>compact(label(x))===tab||compact(label(x))==='1.4'+table&&tab.startsWith('1.4');
    async function setReport(){
      await wait(()=>inp('任务'),'报表任务未显示');
      for(const [i,v] of reportFields.entries()){
        if(reportValues()[i]===v)continue;
        check(i<3,'报表币种不是人民币');
        open(i===0?inp('任务'):refs()[i]);
        if(i===0){
          const folder=await wait(()=>trees().find(e=>label(e).endsWith('财务报表')&&!label(e).includes('标准')),'未见财务报表任务');
          const toggle=folder.closest('li').querySelector('.u-tree-switcher');
          if(toggle?.className.includes('_close'))toggle.click()
        }
        const nodes=()=>trees().filter(x=>normalize(label(x).split(/\s+/).at(-1))===v||i===0&&label(x).endsWith(v));
        await wait(()=>nodes().length,'任务或期间未显示 '+v);
        one(nodes(),'报表选项不唯一 '+v).click();await confirm(v)
      }
      checkReport();
      const search=inp('请搜索');
      enter(search,orgKey);
      search.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Enter',code:'Enter',keyCode:13,which:13,bubbles:true}));
      await delay(920);await idle();
      const {node,code,name}=resolve(orgKey,true);
      node.click();await delay(1550);await idle();
      one(text('.sheet-item','个别报表数'),'未见个别报表数').click();await delay(1450);await idle();
      const sheet=await wait(()=>all('li.report-sheet').find(reportTab),'没有指定的报表页签 '+tab);
      if(!sheet.classList.contains('is-active'))sheet.click();
      await delay(1500);
      checkReport();
      const values=reportValues();
      const monthKey=values[1].slice(0,4)+'-'+values[2].replace('会计月','').padStart(2,'0');
      return {name,code,org:name,period:[monthKey,monthKey],filters:[...values,'个别报表数',tab]}
    }
    if(/登录超时|重新登录|请先登录/.test(body()))return {login:true};
    if(/没有权限|无权访问|无查询权限/.test(body()))return {error:'没有该表查询权限'};
    if(step==='专项查询'){
      document.querySelector('.nc-workbench-icon-open .icon-logo1')?.click();
      if(tab){
        check(!/^[0-9A-Za-z]+-\d{4}$/.test(book)||book.endsWith('-0001'),'个别报表不能按其他账簿编码替代组织');
        return await setReport()
      }
      if(advanced)(await wait(()=>text('.search-super','高级')[0],'未见高级查询')).click();
      else if(!body().includes('查询条件'))
        (await wait(()=>text('button','查询')[0],'未见查询按钮')).click();
      await delay(770);
      const first=await wait(()=>asset?assetRefs()[0]:inp('财务核算账簿'),'未见组织或账簿条件');
      const key=asset?orgKey:book;
      await lookup(first,asset?'搜索财务组织':'账簿编码/账簿名称',key);
      const r=resolve(key,asset);
      if(asset&&/^[0-9A-Za-z]+-\d{4}$/.test(book))check(book===r.code+'-0001','指定账簿与基准账簿不符');
      await chooseNode(r);await delay(620);
      const org=asset?r.name:r.name.replace(/-基准账簿$/,'');
      const name=asset?one([...new Set(assetRefs().map(x=>x.value).filter(v=>v.startsWith(org+'-')))],'未唯一确定资产账簿'):r.name;
      if(asset){
        check(assetRefs().some(x=>x.value===org),'财务组织未生效');
        check(name===(book.startsWith(org+'-')?book:org+'-基准账簿'),'资产账簿与指定范围不符')
      }
      const result={name,org,code:r.code};
      if(cash){
        await setDates();
        const picked=all('label.is-checked,.u-select-selection-selected-value').map(label);
        check(!picked.some(v=>['附表','补充资料','原币','外币'].includes(v)),'现金流量筛选与主表、本币口径不符');
        const item=refs().find(x=>/现金流量(项目|表项)/.test(x.placeholder));
        check(!item?.value||item.value==='所有现金流量','现金流量项目存在限定')
      }
      else{
        await setPeriods();
        if(asset){
          await setAsset();
          result.detail=advanced?(table==='卡片台账'?'在役卡片':''):'按资产类别';
          if(table==='卡片台账'){
            const states=[...inputs(),...all('label.is-checked,.u-select-selection-selected-value').map(label)];
            check(states.some(s=>s.includes('在役'))||body().includes('在役卡片')&&!body().includes('非在役'),'卡片状态未确认')
          }
        }else await setLedger(result)
      }
      check(inputs().includes(name)||inputs().includes(r.code+name),'账簿未生效');
      if(cash){
        check(inputs().includes(dates.join(' ~ ')),'起止日期发生变化');
        result.period=dates.map(x=>x.slice(0,7))
      }else{
        const months=readPeriods().map(x=>x.value);
        result.period=[months[0],months.at(-1)];
        check(result.period.join('/')===period.join('/'),'查询期间发生变化')
      }
      result.filters=[result.detail,...all('label.is-checked,.u-select-selection-selected-value').map(label)].filter(Boolean);
      const submit=asset||cash?text('button','查询').at(-1):text('.searchBtn button','查询').at(-1);
      check(submit,'未见提交查询按钮');
      submit.click();await delay(1850);
      return result
    }
    function checkResult(){
      check(!busy(),'结果仍在加载');
      const values=inputs(),s=compact(body());
      const {code,name,org}=selected;
      if(tab){
        checkReport();
        check(all('.u-tree-node-selected').some(x=>compact(label(x))===compact(code+org)),'当前报表组织不符');
        check(text('.sheet-item.active','个别报表数').length===1&&all('li.report-sheet.is-active').some(reportTab),'报表数类型或当前页签不符');
        if(table!=='所有者权益变动表')
          check(s.includes(compact(org))&&(s.includes(year+'年'+Number(month)+'月')||s.includes(year+'年'+month+'月')),'报表编制单位或月份不符');
        return {status:body().match(/任务状态\s*[:：]\s*([一-龥]{2,8})/)?.[1]||'状态未显示'}
      }
      if(!advanced)check(!text('.searchBtn button','查询').length,'查询条件尚未提交');
      if(asset){
        check(s.includes(compact(name))&&s.includes(start)&&s.includes(end),'固定资产账簿或期间不符')
      }else{
        check(values.includes((cash?dates:period).join('--')),'结果起止期间不符');
        if(table!=='现金流量明细查询')
          check(values.includes(name)||values.includes(code+name)||s.includes(compact(name)),'结果账簿不符');
        if(table==='现金流量明细查询')check(s.includes('分配金额'),'现金流量明细未显示');
        if(table==='三栏式明细账')
          check([...values,s].some(v=>v.includes(subject+'/'+selected.subjectName)||v.includes(subject+'\\'+selected.subjectName)),'当前科目不符');
        if(selected.account)check(s.includes(compact(selected.account))||values.includes(selected.account),'当前子户不符')
      }
      return {}
    }
    if(step==='专项结果'){
      if(busy())return {pending:true};
      if(/未查询到数据|没有符合条件的数据|未查询到符合条件的记录/.test(body()))return {empty:true};
      if(body().includes('未知的错误'))return {error:'系统提示未知的错误，未取得原件'};
      return checkResult()
    }
    if(step==='专项导出'){
      checkResult();
      let btn;
      if(tab)btn=one(text('.btn-item-left','导出当前'),'未见导出当前');
      else if(cash)btn=one(text('button','直接输出'),'未见现金流量直接输出');
      else{
        const icon=all(asset?'.nc-button_area-print-icon,.nc-btnarea-print-icon':'.nc-btnarea-print-icon')[0];
        check(icon,'未见输出菜单');icon.click();await delay(530);
        btn=asset?one(text('.btn-item-left','输出xlsx文件'),'未见输出xlsx文件'):
          one(text('li[btn-code=directprint] .btn-item-left','直接输出'),'未见下拉直接输出')
      }
      // 仅接收当前动作的原生表单，在页面内保留原字段与编码，原件只传回本次任务。
      const path=tab?'/nccloud/epm/datacenter/exportExcel.do':asset?
        '/nccloud/report/widget/lightreport_ajaxexport.do':'/nccloud/gl/accountrep/directprint.do';
      const P=w.HTMLFormElement.prototype,original=P.submit;
      const r=w.__ncReceive={ticket,pending:true,sent:false};
      P.submit=function(){
        const u=new URL(this.action);
        if(this.method.toLowerCase()!=='post'||u.origin!==home.origin||u.pathname!==path)
          return original.call(this);
        if(r.sent)return;
        r.sent=true;
        const form=new w.FormData(this);
        const data=this.enctype==='multipart/form-data'?form:new w.URLSearchParams(form);
        const headers=asset&&data!==form?{'Content-Type':'application/x-www-form-urlencoded'}:{};
        w.fetch(u.href,{method:'POST',body:data,headers,credentials:'same-origin',redirect:'error'}).then(async v=>{
          check(v.status===200,'系统导出返回 HTTP '+v.status);
          check(/^attachment(?:;|$)/i.test(v.headers.get('content-disposition')||''),'系统未返回附件');
          const file=await v.blob();
          const sig=new Uint8Array(await file.slice(0,2).arrayBuffer());
          check(sig[0]===80&&sig[1]===75||sig[0]===208&&sig[1]===207,'响应不是 Excel 原件');
          r.length=file.size;
          const reader=new w.FileReader();
          reader.onload=()=>{r.data=reader.result.split(',')[1];r.pending=false};
          reader.onerror=()=>{r.error='读取系统附件失败'};
          reader.readAsDataURL(file)
        }).catch(e=>{r.error='系统原件接收失败，'+e.message})
      };
      try{
        btn.click();await wait(()=>r.sent,'未收到本次原生导出表单');
        return {sent:true}
      }finally{P.submit=original}
    }
    const r=w.__ncReceive;
    check(r?.ticket===ticket&&r.sent,'本次收件标识不符');
    if(r.error)return {error:r.error};
    if(step==='专项进度')return r.pending?{pending:true}:{length:r.length,size:r.data.length};
    check(step==='专项分块'&&!r.pending,'系统尚未返回完整原件');
    return {data:r.data.slice(req.offset,req.offset+80000)}
  }catch(e){return {error:e.message}}
}
