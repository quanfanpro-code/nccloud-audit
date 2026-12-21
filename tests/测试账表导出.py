import unittest
import sys
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))


class 范围测试(unittest.TestCase):
    def test_账簿必须唯一(self):
        from 账表导出 import 匹配账簿
        self.assertEqual(匹配账簿('甲', [('01','甲公司')]), '01')
        with self.assertRaises(ValueError):
            匹配账簿('甲公司', [('01','甲公司'),('02','甲公司')])

    def test_期间顺序(self):
        from 账表导出 import 期间范围
        self.assertEqual(期间范围('2025-12至2026-01'), ('2025-12','2026-01'))
        with self.assertRaises(ValueError):
            期间范围('2026-02至2026-01')

    def test_旧期间停止(self):
        from 账表导出 import 复核范围
        with self.assertRaises(ValueError):
            复核范围(('甲','2026-01','2026-01'), ['甲','2026-01','2026-02'])


class 原件测试(unittest.TestCase):
    def test_下载完成才可交付(self):
        from 原件核对 import 可收取
        for 本轮, 来源, 完成 in [(1,1,0),(0,1,1),(1,0,1),(1,1,1)]:
            self.assertEqual(可收取(本轮新增=本轮,来源相符=来源,已完成=完成), bool(本轮*来源*完成))

    def test_损坏和危险成员(self):
        from 原件核对 import 读取原件
        with self.assertRaises(ValueError):
            读取原件('原件.zip', b'bad')
        for 名单 in [('../a.xls',),('a.xls','A.xls'),('a.xls','b.txt'),('a.xls',)]:
            包 = BytesIO()
            with ZipFile(包,'w') as z:
                for 名 in 名单:
                    z.writestr(名,b'xls')
            with self.assertRaises(ValueError):
                读取原件('原件.zip', 包.getvalue(), 2)

    def test_凭证表去重及期间(self):
        from 原件核对 import 凭证表
        头 = ('主体账簿','制单日期','凭证类别','凭证号','借方合计','贷方合计')
        行 = ('甲','2025-11-01','记账凭证','0001','1,000','1000')
        范围 = ('甲','2025-11','2025-11')
        self.assertEqual(len(凭证表([[头,行,头]],范围,1)),1)
        for 数据 in [[头,行,行],[头,('乙',*行[1:])],[头,('甲','2025-10-01',*行[2:])],[头,行[:-1]+('5',)]]:
            with self.assertRaises(ValueError):
                凭证表([数据],范围,1)

    def test_异站及旧下载(self):
        from 账表导出 import 下载归属
        数据 = dict(downloaded=True,state='complete',id=8,url='https://site/a',filename=r'C:\Downloads\a.zip')
        self.assertTrue(下载归属(数据,'https://site/home',{7}))
        self.assertFalse(下载归属(数据,'https://site/home',{8}))
        self.assertFalse(下载归属(数据,'https://other/home',set()))


class 序时账测试(unittest.TestCase):
    def test_凭证与分录分别计数(self):
        from 原件核对 import 核对序时账
        行=[('记-01','1','1002','6','0'),('记-01','2','6001','0','6')]
        对照={'记-01':('6','6')}
        self.assertEqual(核对序时账(行,对照),(1,2))
        for 错 in [行+行[:1],行[:1],行+[('记-01','3','','0','0')]]:
            with self.assertRaises(ValueError):
                核对序时账(错,对照)
        with self.assertRaises(ValueError):
            核对序时账(行,对照,4)

    def test_拒绝凭证汇总及缺列(self):
        from 原件核对 import 序时表
        for 头 in [('主体账簿','凭证号','借方合计'),('月','日','凭证号','分录号')]:
            with self.assertRaises(ValueError):
                序时表([[头]],('甲','2026-11','2026-11'))

    def test_跨期日期(self):
        from 原件核对 import 序时表
        头='年 年 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 借方 借方 贷方 贷方'.split()
        列='月 日 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 原币 本币 原币 本币'.split()
        行='12 1 甲 收 记-01 1 收款 1002 人民币 1 1 0 0'.split()
        with self.assertRaisesRegex(ValueError,'日期'):
            序时表([[头,列,行]],('甲','2026-11','2026-11'))


class 余额表测试(unittest.TestCase):
    def test_贷方余额与反向发生(self):
        from 原件核对 import 余额相符
        self.assertTrue(余额相符('-12','5','1','-8'))
        self.assertFalse(余额相符('-12','5','1','8'))

    def test_父子不重复相加(self):
        from 原件核对 import 余额表
        头='科目编码 科目名称 核算账簿名称 期初借方 期初贷方 本期借方 本期贷方 期末借方 期末贷方'.split()
        a=['1001','现金','甲',0,0,5,0,5,0]
        b=['100101','现金下级','甲',0,0,5,0,5,0]
        c=['2001','应付','甲',0,0,0,5,0,5]
        t=['总计','','',0,0,5,5,5,5]
        self.assertEqual(余额表([[头,a,b,c,t]],'甲')[1:],(5,5))
        with self.assertRaises(ValueError):
            余额表([[头,a,b,c,t[:5]+[10,5,10,5]]],'甲')

    def test_方向式两列与净额(self):
        from 原件核对 import 余额表
        头='科目编码 科目名称 方向 期初余额 本期借方 本期贷方 借方累计 贷方累计 方向 期末余额'.split()
        行=[头,['1001','甲','借',5,1,3,1,3,'借',3],['2001','乙','贷',5,3,1,3,1,'贷',3],
           ['总计','','平','',4,4,4,4,'平','']]
        self.assertEqual(余额表([行],'甲',单账簿已核实=True),(2,4,4))
        with self.assertRaises(ValueError):
            余额表([行],'甲')
        行[1][-2]='贷'
        with self.assertRaises(ValueError):
            余额表([行],'甲',单账簿已核实=True)

    def test_币种期间和空白(self):
        from 原件核对 import 余额范围
        for 值 in [[],['01甲','2025-10--2025-11','所有币种','组织本币'],['01甲','2025-11--2025-11','美元','组织本币']]:
            with self.assertRaises(ValueError):
                余额范围(值,'01',('甲','2025-11','2025-11'))


class 口径测试(unittest.TestCase):
    def test_指定辅助维度不能丢失(self):
        from 原件核对 import 核对口径
        for 实际,正确 in [({'维度':'项目'},True),({'维度':'客商'},False),({},False)]:
            self.assertEqual(核对口径({'维度':'项目'},实际),正确)

    def test_报表与资产范围(self):
        from 账表导出 import 专项条件
        for 表,少项 in [('现金流量明细查询','明细或汇总'),('合并报表数据查询','合并方案'),
                      ('卡片台账','资产状态'),('辅助明细账','维度'),('报表数据查询','报表任务')]:
            with self.assertRaisesRegex(ValueError,少项):
                专项条件(表,{},{})

    def test_报表混淆(self):
        from 原件核对 import 核对口径
        self.assertFalse(核对口径({'表名':'个别利润表'},{'表名':'合并利润表'}))
        self.assertFalse(核对口径({'明细或汇总':'明细'},{'明细或汇总':'汇总'}))

    def test_专项行数和金额(self):
        from 原件核对 import 专项核验
        行=[['项目','本期金额'],['甲',15],['乙',-3],['合计',12]]
        self.assertEqual(专项核验([行],['项目','本期金额'],2,{'本期金额':'12'}),2)
        for 数,金额 in [(1,12),(2,15)]:
            with self.assertRaises(ValueError):
                专项核验([行],['项目','本期金额'],数,{'本期金额':金额})


class 交付测试(unittest.TestCase):
    def test_不能把未取得当成无数据(self):
        from 账表导出 import 逐项结果
        self.assertEqual(逐项结果(False,False,False),'未取得')
        self.assertEqual(逐项结果(False,False,True),'系统明确无数据')
        self.assertEqual(逐项结果(True,False,False),'已取得待核')
        self.assertEqual(逐项结果(True,True,False),'已取得且核对通过')

    def test_局部失败和登录失效(self):
        from 账表导出 import 串行
        def 处理(表):
            if 表=='甲':
                raise ValueError('无权限')
            if 表=='丙':
                raise PermissionError('登录失效')
            return {'状态':'已取得且核对通过','文件':['已保存']}
        结果=串行(['甲','乙','丙','丁'],处理)
        self.assertEqual([r['状态'] for r in 结果],['未取得','已取得且核对通过','未取得','未执行'])
        self.assertEqual(结果[1]['文件'],['已保存'])

    def test_只释放任务页(self):
        from 账表导出 import 任务页
        p=任务页('https://site/nccloud/resources/workbench/public/common/main/index.html#/','测试')
        self.assertIsNone(p.关闭())
        self.assertTrue(p.命令[p.命令.index('--session')+1].startswith('nc-'))

    def test_同名原件不覆盖(self):
        from 原件核对 import 归档
        import os
        目录=Path(os.environ.get('NC_TEST_DIR',os.environ['TEMP']))/'NC原件保护测试'
        a=归档(目录,'样例.bin',b'old')
        self.assertEqual(a,归档(目录,'样例.bin',b'old'))
        b=归档(目录,'样例.bin',b'new')
        self.assertNotEqual(a,b)
        self.assertEqual(a.read_bytes(),b'old')
        self.assertEqual(b.read_bytes(),b'new')

    def test_只收原件(self):
        from 账表导出 import 文件核验
        with self.assertRaises(ValueError):
            文件核验('序时账',[[['凭证号','借方合计']]],('甲','2026-11','2026-11'),{})


class 联核测试(unittest.TestCase):
    def test_总额相同也核对每个科目(self):
        from 原件核对 import 科目联核
        行=[(('2026-11','记-01'),'1','1001',5,0),(('2026-11','记-01'),'2','2001',0,5)]
        余额=[['科目编码','本期借方','本期贷方'],['1001',5,0],['2001',0,5],['总计',5,5]]
        self.assertEqual(科目联核(行,[余额]),2)
        余额[1][0]='1002'
        with self.assertRaises(ValueError):
            科目联核(行,[余额])

    def test_缺少关键金额不能当零(self):
        from 原件核对 import 序时表
        头='年 年 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 借方 借方 贷方 贷方'.split()
        列='月 日 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 原币 本币 原币 本币'.split()
        行=['11','1','甲','收','记-01','1','记账','1001','人民币','','','','']
        总=['','','','','','','总计','','','',0,'',0]
        with self.assertRaises(ValueError):
            序时表([[头,列,行,总]],('甲','2026-11','2026-11'))

    def test_同码不同名停止(self):
        from 账表导出 import 匹配账簿
        with self.assertRaises(ValueError):
            匹配账簿('01',[('01','甲'),('01','乙')])


class 页面测试(unittest.TestCase):
    def test_组合显示账簿与起止期(self):
        from 账表导出 import 页面标识
        实际=['01甲','2026-01--2026-03','本币']
        self.assertEqual(页面标识(('甲','2026-01','2026-03'),'01',实际),实际[:2])
        with self.assertRaises(ValueError):
            页面标识(('甲','2026-01','2026-02'),'01',实际)

    def test_没有自动把等待当成零条(self):
        from 账表导出 import 等待结果
        class 页面:
            def 操作(self,步骤):
                return {'pending':True}
        with self.assertRaisesRegex(ValueError,'加载'):
            等待结果(页面(),{},0)

    def test_不接收其他表的下载(self):
        from 账表导出 import 原件名称相符
        self.assertTrue(原件名称相符('科目余额表','科目余额表 (1).xlsx'))
        self.assertTrue(原件名称相符('凭证一览表','总账_凭证_一览表_cloud123.zip'))
        self.assertFalse(原件名称相符('科目余额表','多主体科目余额表.xlsx'))
        self.assertFalse(原件名称相符('序时账','三栏式明细账.xlsx'))

class 自动导出测试(unittest.TestCase):
    def test_十九张表及别名(self):
        from 账表导出 import 核心, 展开表名, 自动表
        self.assertEqual(len(set(核心) | set(自动表)),19)
        self.assertEqual(展开表名(['现流表','财务报表','现流表明细','现金流量明细']),
                         ['现金流量表','资产负债表','利润表','所有者权益变动表','现金流量明细查询'])
        with self.assertRaises(ValueError):
            展开表名(['合并报表数据查询'])

    def test_单月表分月其余保留区间(self):
        from 账表导出 import 分期
        期间=('2025-12','2026-01')
        for 表 in ['卡片台账','折旧计算明细表','利润表']:
            self.assertEqual(list(分期(表,期间)),[(月,月) for 月 in 期间])
        self.assertEqual(list(分期('现金流量明细查询',期间)),[期间])

    def test_不能拿其他表或别的月份冒充(self):
        from 专项导出 import 检查原件
        表组=[[['利润表'],['编制单位：甲公司','2026年11月','单位：元']]]
        for 表,月 in [('现金流量表','2026-11'),('利润表','2026-01')]:
            with self.assertRaises(ValueError):
                检查原件(表,表组,('甲公司',月,月),{})

    def test_拒收不完整文件(self):
        from 专项导出 import 接收
        class 页面:
            def 操作(self,步骤,**参数):
                return {'data':'UEs='}
        with self.assertRaisesRegex(ValueError,'长度'):
            接收(页面(),{},dict(length=7,size=4))


class 审计交付边界测试(unittest.TestCase):
    def 现金明细(self, 单位, 期间):
        return [[
            ['现金流量表项编码', '分配金额', '凭证号'],
            ['1001', 1, '记-1'],
            [f'编制单位：{单位}', 期间],
        ]]

    def 三栏式(self, 月份='11月', 科目='1002\\银行存款'):
        return [[
            ['凭证号', '对方科目', '来源系统'],
            ['记-1', '1001', '总账'],
            ['甲公司', '2026', 月份, 科目],
        ]]

    def test_现金明细正常对照(self):
        from 专项导出 import 检查原件
        检查原件('现金流量明细查询', self.现金明细('甲公司', '2026年11月'),
               ('甲公司', '2026-11', '2026-11'), {})

    def test_现金明细错误单位应拒收(self):
        from 专项导出 import 检查原件
        with self.assertRaises(ValueError):
            检查原件('现金流量明细查询', self.现金明细('乙公司', '2026年11月'),
                   ('甲公司', '2026-11', '2026-11'), {})

    def test_现金明细错误期间应拒收(self):
        from 专项导出 import 检查原件
        with self.assertRaises(ValueError):
            检查原件('现金流量明细查询', self.现金明细('甲公司', '2025年1月'),
                   ('甲公司', '2026-11', '2026-11'), {})

    def test_三栏式正常对照(self):
        from 专项导出 import 检查原件
        检查原件('三栏式明细账', self.三栏式(),
               ('甲公司', '2026-11', '2026-11'), {'subject': '1002'})

    def test_三栏式错误月份应拒收(self):
        from 专项导出 import 检查原件
        with self.assertRaises(ValueError):
            检查原件('三栏式明细账', self.三栏式(月份='1月'),
                   ('甲公司', '2026-11', '2026-11'), {'subject': '1002'})

    def test_三栏式错误科目应拒收(self):
        from 专项导出 import 检查原件
        with self.assertRaises(ValueError):
            检查原件('三栏式明细账', self.三栏式(科目='1001\\库存现金'),
                   ('甲公司', '2026-11', '2026-11'), {'subject': '1002'})


class 跨年及凭证类别回归测试(unittest.TestCase):
    def test_序时账跨年按年分别查询(self):
        from 专项导出 import 分期
        self.assertEqual(
            list(分期('序时账', ('2025-12', '2026-01'))),
            [('2025-12', '2025-12'), ('2026-01', '2026-01')],
        )

    def 构造序时账(self, 第二类别):
        头 = '年 年 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 借方 借方 贷方 贷方'.split()
        列 = '月 日 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 原币 本币 原币 本币'.split()
        甲 = ['11', '1', '甲', '收', '0001', '1', '收款', '1001', '人民币', '5', '5', '0', '0']
        乙 = ['11', '1', '甲', 第二类别, '0001', '2', '付款', '2001', '人民币', '0', '0', '5', '5']
        总 = ['', '', '', '', '', '', '总计', '', '', '', '5', '', '5']
        return [[头, 列, 甲, 乙, 总]]

    def test_同类别正常对照(self):
        from 原件核对 import 序时表
        行 = 序时表(self.构造序时账('收'), ('甲', '2026-11', '2026-11'))
        self.assertEqual(len(行), 2)

    def test_同号不同类别不能合并成一张(self):
        from 原件核对 import 序时表
        with self.assertRaises(ValueError):
            序时表(self.构造序时账('付'), ('甲', '2026-11', '2026-11'))


class 真实联核接口回归测试(unittest.TestCase):
    def test_相符的序时账与凭证表应能联核(self):
        from 原件核对 import 序时表, 凭证表, 核对序时账
        头 = '年 年 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 借方 借方 贷方 贷方'.split()
        列 = '月 日 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 原币 本币 原币 本币'.split()
        甲 = ['11', '1', '甲', '收', '0001', '1', '收款', '1001', '人民币', '5', '5', '0', '0']
        乙 = ['11', '1', '甲', '收', '0001', '2', '付款', '2001', '人民币', '0', '0', '5', '5']
        总 = ['', '', '', '', '', '', '总计', '', '', '', '5', '', '5']
        分录 = 序时表([[头, 列, 甲, 乙, 总]], ('甲', '2026-11', '2026-11'))
        凭证头 = '主体账簿 制单日期 凭证类别 凭证号 借方合计 贷方合计'.split()
        凭证行 = ['甲', '2026-11-01', '收', '0001', '5', '5']
        凭证 = 凭证表([[凭证头, 凭证行]], ('甲', '2026-11', '2026-11'), 1)
        self.assertEqual(核对序时账(分录, 凭证, 2), (1, 2))


class 同批联核交付测试(unittest.TestCase):
    def 生成结果(self, 目录, 科目不符=False):
        import os
        from openpyxl import Workbook
        from 原件核对 import 归档

        def 工作簿(名, 行):
            from datetime import datetime
            import re
            w = Workbook()
            w.properties.created = datetime(1980, 1, 1)
            w.properties.modified = datetime(1980, 1, 1)
            s = w.active
            for 行值 in 行:
                s.append(行值)
            b = BytesIO()
            w.save(b)
            w.close()
            b.seek(0)
            稳定 = BytesIO()
            with ZipFile(b) as 源, ZipFile(稳定, 'w') as 目标:
                for 信息 in 源.infolist():
                    信息.date_time = (1980, 1, 1, 0, 0, 0)
                    数据 = 源.read(信息.filename)
                    if 信息.filename == 'docProps/core.xml':
                        数据 = re.sub(br'(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)',
                                    br'\g<1>1980-01-01T00:00:00Z\g<2>', 数据)
                    目标.writestr(信息, 数据)
            return str(归档(目录, 名, 稳定.getvalue()))

        头 = '年 年 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 借方 借方 贷方 贷方'.split()
        列 = '月 日 核算账簿名称 凭证类别 凭证号 分录号 摘要 科目编码 币种 原币 本币 原币 本币'.split()
        甲 = ['11', '1', '甲', '收', '0001', '1', '收款', '1001', '人民币', '5', '5', '0', '0']
        乙 = ['11', '1', '甲', '收', '0001', '2', '付款', '2001', '人民币', '0', '0', '5', '5']
        总 = ['', '', '', '', '', '', '总计', '', '', '', '5', '', '5']
        序时 = 工作簿('序时账.xlsx', [头, 列, 甲, 乙, 总])
        凭证 = 工作簿('凭证一览表.xlsx', [
            '主体账簿 制单日期 凭证类别 凭证号 借方合计 贷方合计'.split(),
            ['甲', '2026-11-01', '收', '0001', '5', '5'],
        ])
        余额 = 工作簿('科目余额表.xlsx', [
            '科目编码 科目名称 核算账簿名称 期初借方 期初贷方 本期借方 本期贷方 期末借方 期末贷方'.split(),
            ['1002' if 科目不符 else '1001', '现金', '甲', 0, 0, 5, 0, 5, 0],
            ['2001', '应付', '甲', 0, 0, 0, 5, 0, 5],
            ['总计', '', '', 0, 0, 5, 5, 5, 5],
        ])
        共同 = {'范围': ('甲', '2026-11', '2026-11'), '期间': ('2026-11', '2026-11'),
              '状态': '已取得且核对通过'}
        return [
            {'账表': '序时账', '文件': [序时], **共同},
            {'账表': '凭证一览表', '文件': [凭证], '凭证数': 1, **共同},
            {'账表': '科目余额表', '文件': [余额], **共同},
        ]

    def test_同批相符三表联核通过(self):
        import os
        import 账表导出
        self.assertTrue(hasattr(账表导出, '联核交付'), '缺少同批联核入口')
        目录 = Path(os.environ.get('NC_TEST_DIR', os.environ['TEMP'])) / 'NC联核回归测试'
        结果 = self.生成结果(目录)
        账表导出.联核交付(结果)
        self.assertEqual(结果[0]['额外核对'],
                         {'状态': '通过', '凭证数': 1, '分录数': 2, '科目数': 2})

    def test_同批科目不符降级待核(self):
        import os
        import 账表导出
        self.assertTrue(hasattr(账表导出, '联核交付'), '缺少同批联核入口')
        目录 = Path(os.environ.get('NC_TEST_DIR', os.environ['TEMP'])) / 'NC联核回归测试'
        结果 = self.生成结果(目录, 科目不符=True)
        账表导出.联核交付(结果)
        self.assertEqual(结果[0]['额外核对']['状态'], '待核')
        self.assertIn('科目发生额不符', 结果[0]['额外核对']['说明'])


class 额外核对入口测试(unittest.TestCase):
    def test_统一入口提供额外核对(self):
        from 账表导出 import 主程序
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        输出 = StringIO()
        with patch.object(sys, 'argv', ['账表导出.py', '--help']), redirect_stdout(输出):
            with self.assertRaises(SystemExit) as 结果:
                主程序()
        self.assertEqual(结果.exception.code, 0)
        self.assertIn('--额外核对', 输出.getvalue())


if __name__ == '__main__':
    unittest.main()
