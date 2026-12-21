"""在当前已授权的 Edge 配置中执行 NC Cloud 查询。"""
import argparse
import sys
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.parse import urlsplit
import uuid


def 匹配账簿(指定, 候选):
    if not 指定.strip():
        raise ValueError("缺少账套")
    命中 = {码 for 码, 名 in 候选 if 指定 in (码, 名)}
    if not 命中:
        命中 = {码 for 码, 名 in 候选 if 指定 in 名}
    if len(命中) != 1 or len({名 for 码,名 in 候选 if 码 in 命中}) != 1:
        raise ValueError("账簿未唯一确定，请核实编码 " + "、".join(sorted(命中)[:8]))
    return 命中.pop()


def 期间范围(期间):
    段 = 期间.split("至")
    if len(段) > 2 or any(not re.fullmatch(r"\d{4}-\d{2}", s) for s in 段) or 段[0] > 段[-1]:
        raise ValueError("请按系统期间填写 YYYY-MM 或 YYYY-MM至YYYY-MM")
    return 段[0], 段[-1]


def 复核范围(要求, 页面):
    if not all(要求) or tuple(要求) != tuple(页面):
        raise ValueError("账簿或期间不一致，停止导出")


from 原件核对 import 可收取, 读取原件, 工作表, 归档, 凭证表, 安全名


def 下载归属(数据, 入口, 旧号):
    来源 = urlsplit(数据.get('url','').removeprefix('blob:'))
    站 = urlsplit(入口)
    return 可收取(本轮新增=数据.get('id') is not None and 数据['id'] not in 旧号,
                 来源相符=(来源.scheme,来源.netloc) == (站.scheme,站.netloc),
                 已完成=数据.get('downloaded') and 数据.get('state') == 'complete'
                 and Path(数据.get('filename','')).is_absolute())


class 任务页:
    def __init__(self, 入口, 配置):
        u = urlsplit(入口)
        if u.scheme != 'https' or not u.hostname or u.username or not u.path.endswith('/nccloud/resources/workbench/public/common/main/index.html'):
            raise ValueError('请核实当前 NC Cloud 工作台地址')
        self.入口 = 入口
        self.旧号 = set()
        node = shutil.which('node.exe')
        main = Path(shutil.which('opencli.cmd') or '.').parent / 'node_modules/@jackwener/opencli/dist/src/main.js'
        if not node or not main.is_file():
            raise ValueError('本机未找到 Node 或 OpenCLI 入口')
        self.命令 = [node, str(main), '--profile', 配置, 'browser', '--session',
                   'nc-'+uuid.uuid4().hex[:12], '--window', 'background']
        self.标签 = None

    def 启动(self, *args):
        return subprocess.Popen([*self.命令,*args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                encoding='utf-8', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW,
                                env={**os.environ,'OPENCLI_CLOSE_OWNED_TAB':'1'})

    def 取回(self, p, 步骤):
        try:
            out, _ = p.communicate(timeout=395 if 'download' in p.args else 95)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise ValueError(步骤+'超时')
        try:
            r = json.loads(out)
        except ValueError:
            raise ValueError(步骤+'未返回可识别结果') from None
        if not r.get('ok'):
            raise ValueError(步骤+'未完成，请核实当前任务页及浏览器连接')
        return r['data']

    def 打开(self):
        self.标签 = self.取回(self.启动('open',self.入口),'打开工作台')['page']

    def 关闭(self):
        if self.标签:
            self.取回(self.启动('close'),'关闭本任务会话')
            self.标签 = None

    def 操作(self, 步骤, **参数):
        js = Path(__file__).with_name('专项操作.js' if 步骤.startswith('专项') else '页面操作.js').read_text(encoding='utf-8-sig')
        入参 = json.dumps(dict(step=步骤,home=self.入口,**参数),ensure_ascii=False)
        表达式 = '(' + js + ')(' + 入参 + ')'
        结果 = self.取回(self.启动('eval','--tab',self.标签,表达式),步骤)
        if not isinstance(结果,dict):
            raise ValueError(步骤+'未返回页面依据')
        if 结果.get('login'):
            raise PermissionError('当前工作台登录失效或身份发生变化')
        if 结果.get('error'):
            raise ValueError(结果['error'])
        return 结果

    def 下载(self, **参数):
        p = self.启动('wait','download','--tab',self.标签,'--timeout','360000')
        time.sleep(1)
        if p.poll() is not None:
            raise ValueError('下载监听未就绪')
        try:
            self.操作('输出',**参数)
            d = self.取回(p, '已触发输出，等待系统原件')
        finally:
            if p.poll() is None:
                p.kill()
                p.communicate()
        if not 下载归属(d,self.入口,self.旧号):
            raise ValueError('下载来源、编号或完成状态无法确认')
        self.旧号.add(d['id'])
        path = Path(d['filename'])
        if not path.is_file() or path.is_symlink():
            raise ValueError('浏览器报告的下载文件不可用')
        return path, d['id']


from 原件核对 import 核对口径, 专项核验, 余额范围, 余额表, 序时表, 核对序时账, 科目联核

核心 = {'序时账':'序时账', '科目余额表':'科目余额表', '凭证一览表':'凭证查询'}
专项 = {
    '三栏式明细账':('总账','科目 排序 合并分录 币种'),
    '辅助明细账':('总账','科目 维度 核算范围 排序 合并分录 币种'),
    '辅助余额表':('总账','维度 核算范围 币种'),
    '科目辅助余额表':('总账','科目 维度 核算范围 币种'),
    '报表数据查询':('集团报表','报表任务 组织 表名 本期或累计'),
    '合并报表数据查询':('集团财务合并','合并方案 组织 表名 本期或累计'),
    **{名:('总账','项目 币种 明细或汇总') for 名 in ('现金流量查询','现金流量明细查询','现金流量分析表')},
    **{名:('固定资产','财务组织 资产账簿 资产状态') for 名 in
       ('卡片台账','固定资产价值汇总表','折旧计算明细表','固定资产明细账','折旧汇总表')}
}


def 专项条件(表, 要求, 实际):
    缺 = [k for k in 专项[表][1].split() if k not in 要求 or 要求[k] in ('',None)]
    if 缺:
        raise ValueError('需由助手核实 '+'、'.join(缺))
    if not 核对口径(要求,实际):
        raise ValueError('专项条件与页面不一致')
    类型 = {'现金流量查询':'汇总','现金流量明细查询':'明细','现金流量分析表':'分析'}
    if 表 in 类型 and 要求['明细或汇总']!=类型[表]:
        raise ValueError('现金流量表类型不符')


def 逐项结果(取得, 已核实, 明确无数据):
    if 取得:
        return '已取得且核对通过' if 已核实 else '已取得待核'
    return '系统明确无数据' if 明确无数据 else '未取得'


def 串行(表名, 执行):
    结果 = []
    暂停 = ''
    for 表 in dict.fromkeys(表名):
        try:
            r = {'状态':'未执行','说明':暂停} if 暂停 else 执行(表)
        except Exception as e:
            r = {'状态':'未取得','说明':str(e)}
            if isinstance(e,PermissionError):
                暂停 = '已停止后续查询，'+str(e)
        结果.append({'账表':表,**r})
    return 结果


def 文件核验(表, 表组, 范围, 依据):
    if 表=='凭证一览表':
        v = 凭证表(表组,范围,依据.get('count'))
        return {'凭证数':len(v),'借贷各计':str(sum(x[0] for x in v.values()))}
    if 表=='序时账':
        行 = 序时表(表组,范围)
        if '对照' in 依据:
            核对序时账(行,依据['对照'],依据.get('分录数'))
        return {'凭证数':len({x[0] for x in 行}),'分录数':len(行),'借贷各计':str(sum(x[3] for x in 行))}
    if 表=='科目余额表':
        余额范围(依据['labels'],依据['编码'],范围)
        数,借,贷 = 余额表(表组,范围[0],单账簿已核实=True)
        return {'科目数':数,'借贷各计':str(借)}
    专项条件(表,依据['要求'],依据['实际'])
    数 = 专项核验(表组,依据['必要列'],依据['行数'],依据['合计'])
    return {'明细行数':数,'合计':依据['合计']}


def 页面标识(范围, 编码, 页面):
    账簿,开始,结束 = 范围
    名 = 编码+账簿 if 编码+账簿 in 页面 else 账簿
    期间 = 开始+'--'+结束
    条件 = [名,期间] if 期间 in 页面 else [名,开始,结束]
    if not all(x and x in 页面 for x in 条件):
        raise ValueError('专项页面未显示本次账簿或期间')
    return list(dict.fromkeys(条件))


def 原件名称相符(表, 名):
    if 表=='凭证一览表':
        模式=r'(?:总账_)?凭证_?一览表(?:_cloud\d+)?'
    else:
        模式=re.escape(表)
    return bool(re.fullmatch(模式+r'(?: ?\(\d+\))?\.(?:xlsx?|zip)',名,re.I))


def 收件(表, 路径, 编号, 目录, 范围, 依据):
    import hashlib
    if 表 in 核心 and not 原件名称相符(表,路径.name):
        raise ValueError('下载记录的文件名与目标不符，暂不认领')
    原始 = 路径.read_bytes()
    结果 = {'状态':逐项结果(True,False,False),'下载编号':编号,'下载原件':str(路径),
          '摘要':hashlib.sha256(原始).hexdigest(),'范围':范围,'筛选':依据.get('filters',[])}
    try:
        文件 = 读取原件(路径.name,原始,依据.get('件数',1))
        表组 = list(工作表(文件))
        结果.update(文件核验(表,表组,范围,依据))
        if 表 in 专项:
            结果['说明']='已检查明细行数及指定金额，组织、口径及业务勾稽需结合原表复核'
            return 结果
        位置 = 目录 / 安全名(范围[0]) / 安全名(范围[1]+'至'+范围[2]) / 安全名(表)
        结果['文件'] = [str(归档(位置,n,b)) for n,b in 文件]
        结果['状态'] = 逐项结果(True,True,False)
    except Exception as e:
        结果['说明'] = '原件留在下载位置，'+str(e)
    return 结果


def 等待结果(页, 参数, 秒=360):
    截止 = time.monotonic()+秒
    while True:
        r=页.操作('结果',**参数)
        if not r.get('pending'):
            return r
        if time.monotonic()>=截止:
            raise ValueError('已提交查询，系统仍在加载，未取得结果')
        time.sleep(4)


def 取表(页, 表, 账套, 期间, 目录, 对照=None):
    参数 = {'app':核心[表],'module':'总账','book':账套}
    页.操作('菜单',**参数)
    time.sleep(3)
    选项 = 页.操作('账簿',**参数)['books']
    编码 = 匹配账簿(账套,选项)
    范围 = (dict(选项)[编码],*期间)
    参数.update(code=编码,scope=范围)
    条件 = 页.操作('查询',**参数)
    复核范围(范围,条件['scope'])
    结果 = 等待结果(页,参数)
    if 结果.get('empty'):
        return {'状态':逐项结果(False,False,True),'范围':范围,'筛选':条件['filters']}
    if 表=='科目余额表':
        余额范围(结果['labels'],编码,范围)
    if 表=='序时账' and '所有币种' not in 结果['labels']:
        raise ValueError('序时账存在币种筛选')
    路径,编号 = 页.下载(**参数,labels=结果.get('labels'),total=结果.get('count'))
    依据 = {**条件,**结果,'编码':编码}
    if 对照 is not None:
        依据['对照']=对照
    return 收件(表,路径,编号,目录,范围,依据)


from 专项导出 import 自动表, 财务报表, 专项取表, 分期

别名={'现流表':'现金流量表','现金流量明细':'现金流量明细查询','现流表明细':'现金流量明细查询',
    '现金流量表明细':'现金流量明细查询','现流明细':'现金流量明细查询','现流分析表':'现金流量分析表',
    '银行明细账':'三栏式明细账','银行存款明细账':'三栏式明细账','固定资产卡片台账':'卡片台账'}


def 展开表名(表名):
    清单=[]
    for 项 in 表名:
        if 项 in ('财务报表','报表数据查询'):
            清单.extend(财务报表)
            continue
        表=别名.get(项,项)
        if 表 not in 核心 and 表 not in 自动表:
            raise ValueError('不在已接入的账表范围内，'+项)
        清单.append(表)
    return list(dict.fromkeys(清单))


def 联核交付(结果):
    def 表组(项):
        路径 = Path(项['文件'][0])
        return list(工作表(读取原件(路径.name,路径.read_bytes(),1)))

    for 项 in 结果:
        if 项['账表']!='序时账':
            continue
        try:
            if '文件' not in 项:
                raise ValueError('序时账原件未取得')
            同批 = [x for x in 结果 if x.get('范围')==项.get('范围') and x.get('期间')==项.get('期间')]
            凭证 = next((x for x in 同批 if x['账表']=='凭证一览表' and '文件' in x),None)
            余额 = next((x for x in 同批 if x['账表']=='科目余额表' and '文件' in x),None)
            if not 凭证 or not 余额:
                raise ValueError('同批缺少可比的凭证一览表或科目余额表')
            行 = 序时表(表组(项),项['范围'])
            合计 = 凭证表(表组(凭证),项['范围'],凭证['凭证数'])
            核对序时账(行,合计,len(行))
            科目数 = 科目联核(行,表组(余额))
            项['额外核对'] = {'状态':'通过','凭证数':len(合计),'分录数':len(行),'科目数':科目数}
        except Exception as e:
            项['额外核对'] = {'状态':'待核','说明':str(e)}
    return 结果


def 主程序():
    cli=argparse.ArgumentParser(description='按账套和期间下载 NC Cloud 系统原件。')
    cli.add_argument('--账套',required=True)
    cli.add_argument('--期间',required=True,help='YYYY-MM 或 YYYY-MM至YYYY-MM')
    cli.add_argument('--账表','--表名',nargs='+',required=True,help='、'.join([*核心,*自动表,'财务报表','现流表','现流表明细']))
    cli.add_argument('--额外核对',action='store_true',help='同批联核序时账、凭证一览表和科目余额表')
    cli.add_argument('--科目',default='1002',help='三栏式和银行辅助账的科目编码，默认 1002')
    cli.add_argument('--子户',default='',help='辅助明细账的银行子户名称或唯一检索词')
    cli.add_argument('--输出目录',type=Path,default=Path.cwd()/'outputs')
    cli.add_argument('--入口',required=True,help='已登录工作台首页')
    cli.add_argument('--配置',required=True,help='Edge 对应的 OpenCLI 配置')
    a=cli.parse_args()
    try:
        表名=展开表名(a.账表)
        期间=期间范围(a.期间)
        if not a.账套.strip() or not a.科目.strip():
            raise ValueError('账套和科目不能为空')
        if any(t in 自动表 for t in 表名) and any(not 1<=int(p[-2:])<=12 for p in 期间):
            raise ValueError('专项表只支持正常会计月，不能替代调整期')
        if a.额外核对:
            if not {'序时账','凭证一览表','科目余额表'}<=set(表名):
                raise ValueError('额外核对需同批选择序时账、凭证一览表和科目余额表')
            if 期间[0][:4]!=期间[1][:4]:
                raise ValueError('跨年的额外核对请由助手按年分别调用')
    except ValueError as e:
        cli.error(str(e))
    目录=a.输出目录.resolve()
    旧号=set()
    def 单项(任务):
        表,本期=任务
        页=任务页(a.入口,a.配置)
        页.旧号=旧号
        try:
            页.打开()
            if 表 in 自动表:
                return 专项取表(页,表,a.账套.strip(),本期,目录,a.科目.strip(),a.子户.strip())
            return 取表(页,表,a.账套.strip(),本期,目录)
        finally:
            try:
                页.关闭()
            except Exception as e:
                print('本任务标签未确认释放，'+str(e),file=sys.stderr)
    结果=串行(((表,期) for 表 in 表名 for 期 in 分期(表,期间)),单项)
    for r in 结果:
        r['账表'],r['期间']=r['账表']
    if a.额外核对:
        联核交付(结果)
    print(json.dumps(结果,ensure_ascii=False,indent=2))
    通过 = all(r['状态'] in ('已取得且核对通过','已取得且范围核对通过','系统明确无数据') for r in 结果)
    if a.额外核对:
        通过 = 通过 and all(r.get('额外核对',{}).get('状态')=='通过' for r in 结果 if r['账表']=='序时账')
    return 0 if 通过 else 1


if __name__=='__main__':
    raise SystemExit(主程序())
