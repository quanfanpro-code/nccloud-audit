async function 操作(req) {
  const delay = ms => new Promise(r=>setTimeout(r, ms));
  const check = (ok,msg) => {if(!ok) throw Error(msg)};
  const wait = async (f,msg,n=35) => {
    for(let i=0;i<n;i++){const x=f();if(x)return x;await delay(260)}
    throw Error(msg)
  };
  const one = (a,msg) => {check(a.length===1,msg);return a[0]};
  try {
    const home = new URL(req.home);
    if(location.origin!==home.origin || location.pathname!==home.pathname ||
       document.querySelector('input[type=password]')) return {login:true};
    if(req.step==='菜单'){
      await wait(()=>document.querySelector('.nc-workbench-icon-close,.nc-workbench-icon-open'),'工作台未就绪');
      const go=async(moduleName,name)=>{const delay=ms=>new Promise(r=>setTimeout(r,ms));const logo=document.querySelector('.nc-workbench-icon-close .icon-logo1');if(logo)logo.click();if(!document.querySelector('.list-item-content .title span'))await delay(300);const mod=[...document.querySelectorAll('.list-item-content .title span')].find(e=>e.innerText===moduleName);if(!mod)return '无模块';if(!mod.closest('.list-item-content').classList.contains('active'))mod.click();for(let i=0;i<8&&!([...document.querySelectorAll('.content-item .item-app')].some(t=>t.innerText===name));i++)await delay(250);const items=[...document.querySelectorAll('.content-item .item-app')].filter(e=>e.innerText===name);if(items.length!==1)return '';const b=items[0].querySelector('i.app-open');if(!b)return '';let dest='';const original=window.open;try{window.open=function(url){const u=new URL(url,location.href);if(u.origin===location.origin&&u.pathname===location.pathname&&u.hash.startsWith('#/ifr?page='))dest=u.href;return null};b.click();for(let i=0;!dest&&i<7;i++)await new Promise(r=>setTimeout(r,250))}finally{window.open=original}if(dest){location.assign(dest);setTimeout(()=>{if(!document.querySelector("iframe"))location.reload()},1800);return name}return '未取得入口'};
      let name = await go(req.module,req.app);
      if(name!==req.app){await delay(900);name=await go(req.module,req.app)}
      check(name===req.app,'未找到唯一的系统菜单 '+req.app);
      return {name}
    }
    const d = await wait(()=>document.querySelector('iframe')?.contentDocument?.body?.innerText?.includes(req.app)
       && document.querySelector('iframe').contentDocument,'业务页没有加载或登录失效',56);
    check(document.title.includes(req.app),'页面名称不符');
    const all=(s,r=d)=>[...r.querySelectorAll(s)].filter(e=>e.getClientRects().length&&e.offsetWidth);
    const text=(s,t)=>all(s).filter(e=>e.innerText.trim()===t);
    const click=(s,t)=>{const b=one(text(s,t),'未找到唯一的'+t);check(!b.disabled,t+'不可用');b.click()};
    const ok=()=>one(all('button').filter(b=>b.innerText.startsWith('确定')&&!b.disabled),'确认按钮不唯一').click();
    const voucher=req.app==='凭证查询';
    const ref=p=>all('input').filter(x=>x.placeholder===p);
    const open=x=>x.closest('.refer-wrapper').querySelector('.icon-refer').click();
    if(req.step==='账簿'){
      document.querySelector('.nc-workbench-icon-open .icon-logo1')?.click();
      await wait(()=>text(voucher?'.search-super':'.search-component-rowArea button',voucher?'高级':'查询').length,'无法打开筛选');
      if(!d.body.innerText.includes('查询条件')){
        if(voucher)click('.search-super','高级');else click('.search-component-rowArea button','查询')
      }
      await wait(()=>ref('财务核算账簿').length,'未见账簿条件');
      await delay(400);
      open(ref('财务核算账簿').at(-1));
      await wait(()=>ref('账簿编码/账簿名称').length,'未见账簿查询框');
      const box=all('input').find(e=>e.placeholder==='账簿编码/账簿名称');const W=d.defaultView;Object.getOwnPropertyDescriptor(W.HTMLInputElement.prototype,'value').set.call(box,req.book);box.dispatchEvent(new W.Event('input',{bubbles:true}));await delay(1100);
      const books=all('.u-tree-title').map(e=>e.innerText.trim().split(/\s+(.+)/).slice(0,2))
        .filter(x=>x.length===2 && (x[0]===req.book||x[1].includes(req.book)));
      return {books}
    }
    if(req.step==='查询'){
      const t=one(all('.u-tree-title').filter(e=>e.innerText.trim().split(/\s+/)[0]===req.code),'账簿不唯一');
      if(d.body.innerText.includes('已选:（0）'))t.closest('li').querySelector('.u-tree-checkbox').click();
      await delay(450);
      check(d.body.innerText.includes('已选:（1）') && d.body.innerText.split('已选:').at(-1).includes(req.code),'账簿选择与要求不符');
      ok();await delay(800);
      const offset=voucher?2:0;
      const fields=()=>all('.refer-input').slice(offset,offset+3);
      const periods=()=>fields().slice(1);
      for(const [i,p] of req.scope.slice(1).entries()){
        if(periods()[i]?.value===p)continue;
        open(periods()[i]);
        const rows=()=>all('tr').filter(e=>e.innerText.trim().startsWith(p) && /\d{4}-\d\d-\d\d/.test(e.innerText));
        await wait(()=>rows().length,'该会计期间未在当前参照中显示 '+p);
        one(rows(),'期间不唯一').querySelector('td').click();await delay(350);
        ok();await delay(400)
      }
      const scope=[fields()[0].value,...periods().map(e=>e.value)];
      check(JSON.stringify(scope)===JSON.stringify(req.scope),'账簿或期间未生效');
      if(req.app==='科目余额表'){
        for(const option of ['未记账凭证','所有末级']){
          const label=one(text('label.u-checkbox',option),'未见'+option);
          if(!label.classList.contains('is-checked'))label.click();
          await delay(280);
          check(text('label.is-checked',option).length===1,option+'未选中')
        }
      }
      const filters=all('label.is-checked').map(e=>e.innerText.trim()).filter(Boolean);
      click('.searchBtn button','查询');
      await delay(1450);
      return {scope,filters}
    }
    const body=()=>d.body.innerText.replace(/\s+/g,'');
    if(/登录超时|重新登录|请先登录/.test(body()))return {login:true};
    const count=()=>Number(body().match(/共(\d+)条/)?.[1]??-1);
    if(req.step==='结果'){
      if(all('.u-loading-backdrop').length)return {pending:true};
      if(/未查询到数据|没有符合条件的数据|未查询到符合条件的记录/.test(body()))return {empty:true};
      check(!text('.searchBtn button','查询').length,'查询条件未提交成功');
      check(!/无权访问|没有权限|无查询权限/.test(body()),'没有查询权限')
    }
    if(voucher){
      await wait(()=>count()>0,'未取得凭证查询总数');
      if(req.step==='结果')return {count:count()};
      check(req.step==='输出' && req.total===count(),'凭证数发生变化');
      click('button','输出');await delay(450);
      click('li','输出列表');
      await wait(()=>text('label.u-radio','输出到EXCEL文件').length,'没有显示 Excel 输出选项');
      const radio=text('label.u-radio','输出到EXCEL文件')[0];
      if(!radio.classList.contains('is-checked'))radio.click();
      await delay(300);ok();return {sent:true}
    }
    const inputs=()=>all('input').map(x=>x.value);
    const valid=()=>inputs().includes(req.code+req.scope[0]) && inputs().includes(req.scope.slice(1).join('--'));
    await wait(valid,'未见指定账簿和期间的查询结果');
    check(body().includes('科目编码'),'没有出现科目列');
    const labels=inputs();
    if(req.step==='结果')return {labels};
    check(req.step==='输出' && JSON.stringify(labels)===JSON.stringify(req.labels),'结果条件已变化');
    one(all('.nc-btnarea-print-icon'),'未见输出菜单').click();await delay(400);
    const btn=one(all('li[btn-code=directprint] .btn-item-left'),'未见直接输出');
    check(btn.innerText.trim()==='直接输出','输出菜单不符');
    // 系统异步提交的下载表单原本另开窗口。只将本次同站输出送到当前任务页内。
    const w=d.defaultView, P=w.HTMLFormElement.prototype, original=P.submit;
    const sink=d.createElement('iframe');
    sink.name='nc_export_'+Date.now();sink.style.display='none';d.body.append(sink);
    let sent=false;
    P.submit=function(){
      const u=new URL(this.action);
      if(this.target==='_blank' && u.origin===home.origin && u.pathname==='/nccloud/gl/accountrep/directprint.do'){
        this.target=sink.name;sent=true
      }
      return original.call(this)
    };
    try{
      btn.click();await wait(()=>sent,'未见系统提交直接输出表单');
      return {sent}
    }finally{P.submit=original}
  }catch(e){return {error:e.message}}
}