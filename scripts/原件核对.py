"""仅以只读方式打开系统原件，永不调用工作簿保存。"""
from datetime import date
from decimal import Decimal
from io import BytesIO
import os
from pathlib import Path
import re
import warnings
from zipfile import ZipFile, BadZipFile


def 可收取(*, 本轮新增, 来源相符, 已完成):
    return bool(本轮新增 and 来源相符 and 已完成)


def 安全名(名):
    if not 名 or 名 in ('.','..') or os.path.isreserved(名) or re.search(r'[\\/:\x00-\x1f]', 名):
        raise ValueError("文件名或路径越界")
    return 名


def 读取原件(名称, 数据, 预计=None):
    if Path(安全名(名称)).suffix.lower() == '.zip':
        try:
            with ZipFile(BytesIO(数据)) as z:
                项 = z.infolist()
                if sum(i.file_size for i in 项) > 512*1024**2:
                    raise ValueError('解包超出内存保护范围')
                名单 = [安全名(i.filename) for i in 项]
                if len(set(n.casefold() for n in 名单)) != len(名单) or z.testzip():
                    raise ValueError("压缩包重名或校验失败")
                内容 = [(n, z.read(n)) for n in 名单]
        except (BadZipFile, RuntimeError) as e:
            raise ValueError("无法完整读取系统压缩包") from e
    else:
        内容 = [(名称, 数据)]
    if not 内容 or (预计 is not None and len(内容) != 预计):
        raise ValueError("文件数量不符")
    for n,b in 内容:
        if not b or Path(n).suffix.lower() not in ('.xls','.xlsx'):
            raise ValueError("没有可确认的 Excel 原件")
    return 内容


def 归档(目录, 名, 数据):
    目录.mkdir(parents=True, exist_ok=True)
    原名 = Path(安全名(名))
    for k in range(1,10000):
        p = 目录 / (名 if k == 1 else f'{原名.stem} ({k}){原名.suffix}')
        try:
            with p.open('xb') as f:
                f.write(数据)
        except FileExistsError:
            if p.is_symlink() or not p.is_file() or p.read_bytes() != 数据:
                continue
        if p.read_bytes() != 数据:
            raise ValueError("归档校验失败")
        return p
    raise ValueError('同名文件过多')


def 工作表(文件):
    for 名, 数据 in 文件:
        if 名.lower().endswith('.xls'):
            import xlrd
            w = xlrd.open_workbook(file_contents=数据)
            for s in w.sheets():
                yield [s.row_values(i) for i in range(s.nrows)]
        else:
            import openpyxl
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="Workbook contains no default style.*")
                w = openpyxl.load_workbook(BytesIO(数据), read_only=True, data_only=True, keep_links=False)
            try:
                for s in w:
                    s.reset_dimensions()
                    yield list(s.values)
            finally:
                w.close()


def 文(x):
    return '' if x is None else str(x).strip()


def 金额(x):
    v = Decimal(文(x).replace(',','') or '0')
    if not v.is_finite():
        raise ValueError('金额无效')
    return v


def 表行(表组, 必须):
    for 表 in 表组:
        头 = None
        for r in 表:
            行 = list(map(文,r))
            if not any(行) or 行[0] == '【用友网络】':
                continue
            if set(必须) <= set(行):
                if any(行.count(k) != 1 for k in 必须):
                    raise ValueError("表头存在重复字段")
                头 = 行
            elif 头:
                yield dict(zip(头,行))
        if 头 is None and any(any(map(文,r)) for r in 表):
            raise ValueError('有效工作表缺少必要列或表型不符')


def 日期检查(日期, 范围):
    月 = date.fromisoformat(日期[:10]).isoformat()[:7]
    if not 范围[1] <= 月 <= 范围[2]:
        raise ValueError('日期超出期间')
    return 月


def 凭证表(表组, 范围, 总数):
    结果 = {}
    for r in 表行(表组, '主体账簿 制单日期 凭证类别 凭证号 借方合计 贷方合计'.split()):
        月 = 日期检查(r['制单日期'], 范围)
        键 = (月, r['凭证类别'], r['凭证号'])
        借,贷 = 金额(r['借方合计']),金额(r['贷方合计'])
        if (r['主体账簿'] != 范围[0] or not all(键) or 键 in 结果 or 借 != 贷
                or not (r['借方合计'] or r['贷方合计'])):
            raise ValueError("凭证账簿、字号或借贷金额异常")
        结果[键] = (借,贷)
    if not 结果 or len(结果) != 总数:
        raise ValueError("凭证数与系统不符或缺少系统总数")
    return 结果


def 核对序时账(分录列表, 凭证合计, 分录数=None):
    已见, 汇总 = set(), {}
    for 号, 行号, 科目, 借, 贷 in 分录列表:
        if not all((号, 行号, 科目)) or (号, 行号) in 已见:
            raise ValueError("分录标识缺失或重复")
        已见.add((号, 行号))
        a,b = 汇总.get(号,(0,0))
        汇总[号] = (a+金额(借), b+金额(贷))
    if 分录数 is not None and len(已见) != 分录数:
        raise ValueError('分录数不符')
    if not 汇总 or 汇总 != {k:(金额(a),金额(b)) for k,(a,b) in 凭证合计.items()}:
        raise ValueError("凭证范围或逐张金额不符")
    return len(汇总), len(已见)


def 序时表(表组, 范围):
    行, 总计 = [], []
    if 范围[1][:4] != 范围[2][:4]:
        raise ValueError("表内仅列月日，跨年无法确认日期")
    for 表 in 表组:
        头 = 列 = None
        for r in 表:
            a = list(map(文,r))
            if not any(a) or a[0]=='【用友网络】':
                continue
            if {'核算账簿名称','凭证类别','凭证号','分录号','科目编码','摘要','币种'} <= set(a):
                if '借方' in a and '贷方' in a:
                    头 = a
                    continue
                if 头 and a[:2] == ['月','日']:
                    列 = [x+y if x in ('借方','贷方') else y for x,y in zip(头,a)]
                    if not all(列.count(k)==1 for k in ('借方本币','贷方本币')):
                        raise ValueError("无法确定本币金额列")
                    continue
            if 列 is None:
                continue
            d = dict(zip(列,a))
            借,贷 = 金额(d['借方本币']),金额(d['贷方本币'])
            if d['摘要']=='总计' and not d['凭证号']:
                总计.append((借,贷))
                continue
            if d['核算账簿名称'] != 范围[0] or not d['币种']:
                raise ValueError('分录账簿或币种不符')
            if not(d['借方本币'] or d['贷方本币']):
                raise ValueError('分录两侧均无本币金额')
            日期 = f"{范围[1][:4]}-{int(d['月']):02}-{int(d['日']):02}"
            月 = 日期检查(日期,范围)
            if not d['凭证类别'] or not d['凭证号'] or not d['分录号'].isdigit() or not d['科目编码']:
                raise ValueError("凭证类别、号码、分录号或科目缺失")
            行.append(((月,d['凭证类别'],d['凭证号']),d['分录号'],d['科目编码'],借,贷))
        if 列 is None and any(any(map(文,r)) for r in 表):
            raise ValueError("序时账缺少分录列或本币表头")
    借,贷 = sum(x[3] for x in 行),sum(x[4] for x in 行)
    if not 行 or 借!=贷 or 总计!=[(借,贷)]:
        raise ValueError("缺少序时账总计或本币合计不符")
    逐张 = {}
    for k,i,科目,a,b in 行:
        x,y = 逐张.get(k,(0,0))
        逐张[k] = (x+a,y+b)
    if any(x!=y for x,y in 逐张.values()) or len({(k,i) for k,i,*_ in 行}) != len(行):
        raise ValueError('存在重复分录或单张借贷不平')
    return 行


def 余额相符(期初净额, 借方发生, 贷方发生, 期末净额):
    return 金额(期初净额)+金额(借方发生)-金额(贷方发生)==金额(期末净额)


def 余额范围(标签, 编码, 范围):
    if not (编码+范围[0] in 标签 and '--'.join(范围[1:]) in 标签
            and '本币' in 标签 and '账簿本币' in 标签):
        raise ValueError('未确认余额表账簿、本币及实际起止期')


def 方向净额(方向, 数值):
    v = 金额(数值)
    if 方向=='平' and v==0:
        return v
    if 方向 not in ('借','贷') or v<0:
        raise ValueError('无法识别余额方向')
    return v if 方向=='借' else -v


def 余额表(表组, 账簿, 单账簿已核实=False):
    表组 = list(表组)
    if any('期初余额' in r for s in 表组 for r in s):
        if not 单账簿已核实:
            raise ValueError('方向式余额表需先核实页面账簿及期间')
        标准 = []
        for s in 表组:
            新 = []
            for r in s:
                if '期初余额' in r:
                    r=list(r)
                    for 端 in ('期初','期末'):
                        i=r.index(端+'余额')
                        if not i or r[i-1]!='方向':
                            raise ValueError('余额方向列不明确')
                        r[i-1]=端+'方向'
                新.append(r)
            标准.append(新)
        必须='科目编码 科目名称 期初方向 期初余额 本期借方 本期贷方 期末方向 期末余额'.split()
        已见,合计={},[]
        for r in 表行(标准,必须):
            k=r['科目编码']
            if r.get('核算账簿名称') and r['核算账簿名称']!=账簿:
                raise ValueError('账簿与查询条件不符')
            值=(方向净额(r['期初方向'],r['期初余额']),金额(r['本期借方']),
                金额(r['本期贷方']),方向净额(r['期末方向'],r['期末余额']))
            if not 余额相符(*值):
                raise ValueError('余额不符 '+k)
            if k=='总计':
                合计.append(值)
            elif not k or k in 已见 or not r['科目名称']:
                raise ValueError('科目标识不完整或重复')
            else:
                已见[k]=值
        if any(k[:i] in 已见 for k in 已见 for i in range(1,len(k))):
            raise ValueError('末级科目中出现上下级混列，需核实')
        if not 已见 or 合计!=[tuple(map(sum,zip(*已见.values())))]:
            raise ValueError('科目合计与系统不一致')
        a,c,d,e=合计[0]
        if a or c!=d or e:
            raise ValueError('借贷不平')
        return len(已见),c,d
    数列 = '期初借方 期初贷方 本期借方 本期贷方 期末借方 期末贷方'.split()
    明细, 合计 = {}, []
    for r in 表行(表组, ['科目编码','科目名称','核算账簿名称',*数列]):
        码 = r['科目编码']
        值 = tuple(金额(r[k]) for k in 数列)
        a,b,c,d,e,f = 值
        if not 余额相符(a-b,c,d,e-f):
            raise ValueError('期初、发生、期末不符 '+码)
        if 码=='总计':
            合计.append(值)
        elif not 码 or 码 in 明细 or r['核算账簿名称']!=账簿 or not r['科目名称']:
            raise ValueError('账簿、币种或科目明细需复核')
        else:
            明细[码] = 值
    # 同列出现上下级时仅计一次，优先取最外层科目，并与系统合计独立核对。
    同层 = [v for k,v in 明细.items() if not any(k[:i] in 明细 for i in range(1,len(k)))]
    if not 同层 or 合计 != [tuple(map(sum,zip(*同层)))]:
        raise ValueError('科目层级或合计无法确认')
    a,b,c,d,e,f = 合计[0]
    if c!=d or a!=b or e!=f:
        raise ValueError('余额表借贷未平')
    return len(明细),c,d


def 核对口径(要求, 实际):
    return bool(要求) and all(k in 实际 and 实际[k]==v for k,v in 要求.items())


def 专项核验(表组, 必须列, 行数, 合计):
    """仅用于逐行可加的同级明细，含多层小计的报表由助手另行复核。"""
    if not 必须列 or not 合计 or not set(合计)<=set(必须列) or not 行数:
        raise ValueError('专项核验缺少列名、行数或金额依据')
    金额列 = {k:Decimal(0) for k in 合计}
    数 = 0
    总计 = []
    for r in 表行(表组, 必须列):
        键 = r[必须列[0]]
        if not 键 or '小计' in 键:
            raise ValueError('含小计或缺少明细标识，请按层级复核')
        值 = {k:金额(r[k]) for k in 合计}
        if 键 in ('合计','总计'):
            总计.append(值)
            continue
        数 += 1
        for k,v in 值.items():
            金额列[k] += v
    if 数!=行数 or 金额列!={k:金额(v) for k,v in 合计.items()} or (总计 and 总计!=[金额列]):
        raise ValueError('行数或金额与系统不一致')
    return 数


def 科目联核(分录, 余额表组):
    发生 = {}
    for _,_,码,借,贷 in 分录:
        a,b = 发生.get(码,(0,0))
        发生[码] = (a+金额(借),b+金额(贷))
    余额 = {}
    for r in 表行(余额表组,['科目编码','本期借方','本期贷方']):
        码 = r['科目编码']
        if 码=='总计':
            continue
        if not 码 or 码 in 余额:
            raise ValueError("科目标识重复或缺失")
        余额[码]=(金额(r['本期借方']),金额(r['本期贷方']))
    不符=[码 for 码 in 发生.keys()|余额.keys() if 发生.get(码,(0,0))!=余额.get(码,(0,0))]
    if 不符:
        raise ValueError('科目发生额不符，需核实凭证及科目范围 '+ '、'.join(sorted(不符)[:8]))
    return len(发生)
