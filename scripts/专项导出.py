"""只接收本轮系统原件。财务报表按当前页签导出，总账和资产按系统查询结果导出。"""
import base64
import calendar
import hashlib
import re
import time
import uuid

from 原件核对 import 安全名, 归档, 工作表, 读取原件


财务报表 = {'资产负债表':'1.1资产负债表','利润表':'1.2利润表',
        '现金流量表':'1.3现金流量表','所有者权益变动表':'1.4所有者权变动表'}
资产表 = {'卡片台账':'卡片台账','固定资产明细账':'资产明细查询',
       '固定资产价值汇总表':'价值汇总查询','折旧计算明细表':'折旧计算明细查询','折旧汇总表':'折旧汇总查询'}
现金表 = {'现金流量查询':'现金流量表项','现金流量明细查询':'现金流量表项编码 分配金额 凭证号',
       '现金流量分析表':'摘要 现金流量表项 金额'}
明细表 = {'三栏式明细账':'凭证号 对方科目 来源系统','辅助明细账':'凭证号 对方科目 银行账户名称',
       '科目辅助余额表':'科目编码 科目名称 辅助核算 期末余额','辅助余额表':'银行账户名称 科目名称 期末余额'}
自动表 = {**dict.fromkeys(财务报表,'集团报表'), **dict.fromkeys(资产表,'固定资产'),
        **dict.fromkeys(现金表,'总账'), **dict.fromkeys(明细表,'总账')}
单月表 = {*财务报表,'卡片台账','折旧计算明细表'}


def 分期(表, 期间):
    开始,结束=期间
    if 表=='序时账':
        for 年 in range(int(开始[:4]),int(结束[:4])+1):
            yield max(开始,f'{年}-01'),min(结束,f'{年}-12')
        return
    if 表 not in 单月表:
        yield 期间
        return
    月=开始
    while 月<=结束:
        yield 月,月
        年,数=map(int,月.split('-'))
        月=f'{年+数//12:04}-{数%12+1:02}'


def 范围相符(内容, 单位, 开始, 结束, 科目=''):
    if not any(单位 in x for x in 内容):
        return False
    for 期间 in dict.fromkeys((开始,结束)):
        年,月 = 期间.split('-')
        数 = int(月)
        完整 = any(f'{年}-{月}' in x or f'{年}/{月}' in x or f'{年}年{数}月' in x for x in 内容)
        分列 = 年 in 内容 and any(x in (f'{月}月',f'{数}月') for x in 内容)
        if not 完整 and not 分列:
            return False
    return not 科目 or any(x==科目 or x.startswith((科目+'\\',科目+'/',科目+' ')) for x in 内容)


def 检查原件(表, 表组, 范围, 条件):
    单位,开始,结束=范围
    if not 表组 or not 表组[0]:
        raise ValueError('未取得可读取的工作表')
    头=[{str(x).strip() for x in 行 if x is not None} for 行 in 表组[0][:6]]
    内容=set().union(*头)
    if 表 in 财务报表:
        年,月=开始.split('-')
        相符=表 in 头[0]
        if 表!='所有者权益变动表':
            相符=相符 and '编制单位：'+单位 in 内容 and any(
                re.fullmatch(fr'{年}年0?{int(月)}月(?:\d{{1,2}}日)?',x) for x in 内容)
    elif 表 in 资产表:
        查询期=开始 if 表 in 单月表 else 开始+' - '+结束
        相符=资产表[表] in 头[0] and {单位,条件['org'],查询期}<=内容
        if 表 not in ('卡片台账','固定资产明细账'):
            相符=相符 and '资产类别' in 内容
    else:
        必须=set((现金表|明细表)[表].split())
        相符=any(必须<=行 for 行 in 头)
        科目=条件['subject'] if 表 in 明细表 else ''
        相符=相符 and 范围相符(内容,单位,开始,结束,科目)
        if 表 in ('辅助余额表','科目辅助余额表'):
            相符=相符 and any(x.startswith(条件['subject']+'\\') for x in 内容)
        if 表=='辅助明细账':
            相符=相符 and 条件['account'] in 内容
    if not 相符:
        raise ValueError('原件表头与指定账表、单位、期间或筛选条件不符')


def 接收(页, 参数, 状态):
    长度=状态['length']
    if 长度<=0 or 状态['size']!=(长度+2)//3*4:
        raise ValueError('系统原件长度不符')
    数据=bytearray()
    for 偏移 in range(0,状态['size'],80000):
        块=页.操作('专项分块',**参数,offset=偏移)['data']
        数据.extend(base64.b64decode(块,validate=True))
    if len(数据)!=长度:
        raise ValueError('系统原件接收长度不符')
    return bytes(数据)


def 等待(页, 步骤, 参数):
    截止=time.monotonic()+360
    while True:
        结果=页.操作(步骤,**参数)
        if not 结果.get('pending'):
            return 结果
        if time.monotonic()>=截止:
            raise ValueError(步骤+'超时，未重复提交')
        time.sleep(2)


def 专项取表(页, 表, 账套, 期间, 目录, 科目='1002', 子户=''):
    起,止=期间
    年,月=map(int,止.split('-'))
    参数=dict(app='报表数据查询' if 表 in 财务报表 else 表, module=自动表[表],
            table=表,book=账套,period=期间,tab=财务报表.get(表),cash=表 in 现金表,
            single=表 in 单月表,dates=[起+'-01',止+f'-{calendar.monthrange(年,月)[1]}'],
            subject=科目 if 表 in 明细表 else '',account=子户 if 表=='辅助明细账' else '',
            ticket=uuid.uuid4().hex)
    页.操作('菜单',**参数)
    time.sleep(2.5)
    页.操作('专项刷新',**参数)
    time.sleep(3)
    依据=页.操作('专项查询',**参数)
    范围=(依据['name'],*期间)
    if not 范围[0] or tuple(依据['period'])!=期间:
        raise ValueError('实际单位或期间与请求不符')
    参数['selected']=依据
    结果={'范围':范围,'筛选':依据['filters']}
    页面=等待(页,'专项结果',参数)
    if 页面.get('empty'):
        return {**结果,'状态':'系统明确无数据'}
    if 页面.get('status'):
        结果['报表状态']=页面['status']
    页.操作('专项导出',**参数)
    状态=等待(页,'专项进度',参数)
    数据=接收(页,参数,状态)
    扩展='.xlsx' if 数据.startswith(b'PK') else '.xls'
    范围名=起 if 起==止 else 起+'至'+止
    说明=依据.get('detail','')
    if 表 in 财务报表:
        说明='个别报表数_'+页面.get('status','状态未显示')
    文件名=安全名('_'.join(filter(None,[范围名,表,说明,'系统原件']))+扩展)
    文件=读取原件(文件名,数据,1)
    检查原件(表,list(工作表(文件)),范围,依据)
    位置=目录/安全名(范围[0])/安全名(范围名)/表
    路径=归档(位置,文件名,数据)
    return {**结果,'状态':'已取得且范围核对通过','文件':[str(路径)],'摘要':hashlib.sha256(数据).hexdigest()}
