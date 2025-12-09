import requests
import pandas as pd
from datetime import datetime, timedelta
import time
import random
import json
import re
from urllib3.exceptions import InsecureRequestWarning
import warnings

# 禁用SSL警告
warnings.filterwarnings('ignore', category=InsecureRequestWarning)

class EastMoneyFullDataCollector:
    """
    东方财富完整资金流向数据采集系统 - 支持今日、3日、5日数据
    """
    
    def __init__(self):
        # API基础URL
        self.base_url = "https://push2.eastmoney.com/api"
        
        # 请求头
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        ]
        
        # 创建会话
        self.session = requests.Session()
        self.session.verify = False
        
        # 更新会话适配器
        adapter = requests.adapters.HTTPAdapter(
            max_retries=3,
            pool_connections=20,
            pool_maxsize=20
        )
        self.session.mount('https://', adapter)
        self.session.mount('http://', adapter)
        
        # 定义不同周期的字段映射（只保留今日、3日、5日）
        self.period_fields = {
            'today': {
                '主力净流入': 'f62',
                '超大单净流入': 'f66',
                '大单净流入': 'f69',
                '中单净流入': 'f72',
                '小单净流入': 'f75',
                '主力净占比': 'f184',
                '超大单净占比': 'f78',
                '大单净占比': 'f81',
                '中单净占比': 'f84',
                '小单净占比': 'f87'
            },
            '3day': {
                '主力净流入': 'f267',
                '超大单净流入': 'f268',
                '大单净流入': 'f269',
                '中单净流入': 'f270',
                '小单净流入': 'f271',
                '主力净占比': 'f272',
                '超大单净占比': 'f273',
                '大单净占比': 'f274',
                '中单净占比': 'f275',
                '小单净占比': 'f276'
            },
            '5day': {
                '主力净流入': 'f164',
                '超大单净流入': 'f165',
                '大单净流入': 'f166',
                '中单净流入': 'f167',
                '小单净流入': 'f168',
                '主力净占比': 'f169',
                '超大单净占比': 'f170',
                '大单净占比': 'f171',
                '中单净占比': 'f172',
                '小单净占比': 'f173'
            }
        }
        
    def _random_delay(self, min_delay=2.0, max_delay=4.0):
        """随机延迟，避免请求过快"""
        delay = random.uniform(min_delay, max_delay)
        time.sleep(delay)
    
    def _get_headers(self):
        """获取请求头"""
        return {
            'User-Agent': random.choice(self.user_agents),
            'Accept': 'application/json, text/plain, */*',
            'Accept-Encoding': 'gzip, deflate, br',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Connection': 'keep-alive',
            'Host': 'push2.eastmoney.com',
            'Referer': 'https://data.eastmoney.com/',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-site',
        }
    
    def _safe_float(self, value, default=0.0):
        """安全转换为浮点数"""
        try:
            if value is None:
                return default
            return float(value)
        except (ValueError, TypeError):
            return default
    
    def _format_percent(self, value):
        """格式化百分比"""
        try:
            num = self._safe_float(value)
            return f"{num:+.2f}%"
        except:
            return "0.00%"
    
    def _format_amount(self, value):
        """格式化金额显示"""
        try:
            num = self._safe_float(value)
            if abs(num) >= 100000000:
                return f"{num/100000000:.2f}亿"
            elif abs(num) >= 10000:
                return f"{num/10000:.2f}万"
            else:
                return f"{num:.0f}元"
        except:
            return "0元"
    
    def _make_request(self, url, params=None, max_retries=3):
        """执行HTTP请求"""
        for attempt in range(max_retries):
            try:
                self._random_delay()
                headers = self._get_headers()
                
                response = self.session.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=20
                )
                
                if response.status_code == 200:
                    try:
                        return response.json()
                    except json.JSONDecodeError:
                        # 尝试不同的编码
                        try:
                            text = response.content.decode('gbk', errors='ignore')
                            return json.loads(text)
                        except:
                            try:
                                text = response.content.decode('utf-8', errors='ignore')
                                # 尝试提取JSON
                                match = re.search(r'(\{.*\})', text, re.DOTALL)
                                if match:
                                    return json.loads(match.group())
                            except:
                                pass
                elif response.status_code == 429:
                    print(f"请求过于频繁，等待15秒...")
                    time.sleep(15)
                elif response.status_code == 403:
                    print(f"访问被拒绝，等待10秒...")
                    time.sleep(10)
                else:
                    print(f"HTTP错误: {response.status_code}")
                    
            except Exception as e:
                print(f"请求异常: {e}")
                if attempt < max_retries - 1:
                    time.sleep(random.uniform(5, 10))
        
        print(f"所有重试都失败了")
        return None
    
    def _get_money_flow_data(self, market_type, period="today", count=50, sort_desc=True):
        """
        通用获取资金流向数据方法
        
        Args:
            market_type: 市场类型 'stocks', 'concept', 'industry'
            period: 时间周期 'today', '3day', '5day'
            count: 返回数量
            sort_desc: 是否降序排序（True为从大到小，False为从小到大）
        """
        # 市场类型映射
        market_map = {
            'stocks': 'm:0 t:6,m:0 t:80,m:1 t:2,m:1 t:23',  # 所有A股
            'concept': 'm:90 t:3',  # 概念板块
            'industry': 'm:90 t:2',  # 行业板块
        }
        
        fs = market_map.get(market_type, market_map['stocks'])
        
        # 获取当前周期的字段映射
        fields_config = self.period_fields.get(period, self.period_fields['today'])
        
        # 构建字段列表
        base_fields = [
            'f1', 'f2', 'f3', 'f4', 'f5', 'f6', 'f7', 'f8', 'f9', 'f10',  # 基础数据
            'f12', 'f13', 'f14', 'f15', 'f16', 'f17', 'f18',  # 代码和名称
        ]
        
        # 添加资金字段
        money_fields = [
            fields_config['主力净流入'], fields_config['主力净占比'],
            fields_config['超大单净流入'], fields_config['超大单净占比'],
            fields_config['大单净流入'], fields_config['大单净占比'],
            fields_config['中单净流入'], fields_config['中单净占比'],
            fields_config['小单净流入'], fields_config['小单净占比']
        ]
        
        # 对于板块，还需要主力净流入最大股字段
        if market_type in ['concept', 'industry']:
            money_fields.append('f174')  # 主力净流入最大股
        
        all_fields = base_fields + money_fields
        fields_str = ','.join(all_fields)
        
        url = f"{self.base_url}/qt/clist/get"
        params = {
            'pn': '1',
            'pz': str(count),
            'po': '1' if sort_desc else '0',  # 排序方向：1降序，0升序
            'np': '1',
            'ut': 'bd1d9ddb04089700cf9c27f6f7426281',  # 更换ut参数
            'fltt': '2',
            'invt': '2',
            'fid': fields_config['主力净流入'],  # 排序字段
            'fs': fs,
            'fields': fields_str,
            '_': str(int(time.time() * 1000))
        }
        
        # 根据市场类型和周期生成友好的显示名称
        period_names = {
            'today': '今日',
            '3day': '3日',
            '5day': '5日'
        }
        
        market_names = {
            'stocks': '个股',
            'concept': '概念板块',
            'industry': '行业板块'
        }
        
        period_name = period_names.get(period, period)
        market_name = market_names.get(market_type, market_type)
        
        print(f"正在获取{market_name}{period_name}资金流向数据...")
        
        data = self._make_request(url, params)
        
        if data and data.get('rc') == 0:
            items = data['data']['diff']
            processed_data = []
            
            for item in items:
                # 基础信息
                if market_type == 'stocks':
                    record = {
                        '股票代码': item.get('f12', ''),
                        '股票名称': item.get('f14', ''),
                        '最新价': self._safe_float(item.get('f2', 0)),
                        '涨跌幅': self._format_percent(item.get('f3', 0)),
                    }
                else:
                    record = {
                        '板块代码': item.get('f12', ''),
                        '板块名称': item.get('f14', ''),
                        '涨跌幅': self._format_percent(item.get('f3', 0)),
                        '主力净流入最大股': item.get('f174', ''),
                    }
                
                # 资金流向数据
                money_data = {}
                for field_name, field_key in fields_config.items():
                    if field_key in item:
                        value = item.get(field_key, 0)
                        
                        if '净流入' in field_name:
                            # 金额字段
                            money_data[f'{period_name}_{field_name}_净额'] = self._safe_float(value)
                            money_data[f'{period_name}_{field_name}_净额_显示'] = self._format_amount(value)
                        elif '净占比' in field_name:
                            # 占比字段
                            money_data[f'{period_name}_{field_name}'] = f"{self._safe_float(value):.2f}%"
                
                # 合并基础信息和资金数据
                record.update(money_data)
                processed_data.append(record)
            
            df = pd.DataFrame(processed_data)
            
            print(f"成功获取 {len(df)} 条数据")
            return df
        
        print(f"获取数据失败")
        return pd.DataFrame()
    
    # ========================== 个股资金流向数据 ==========================
    
    def get_stock_money_flow(self, period="today", count=50):
        """获取个股资金流向数据"""
        return self._get_money_flow_data('stocks', period, count, sort_desc=True)
    
    # ========================== 概念板块资金流向数据 ==========================
    
    def get_concept_money_flow(self, period="today", count=50):
        """获取概念板块资金流向数据"""
        return self._get_money_flow_data('concept', period, count, sort_desc=True)
    
    # ========================== 行业板块资金流向数据 ==========================
    
    def get_industry_money_flow(self, period="today", count=50):
        """获取行业板块资金流向数据"""
        return self._get_money_flow_data('industry', period, count, sort_desc=True)
    
    # ========================== 主力净占比排名数据 ==========================
    
    def get_main_force_ranking(self, period="today", count=50):
        """
        获取主力净占比排名数据
        
        注意：这个接口使用不同的字段配置
        """
        # 主力净占比的字段映射
        ranking_fields = {
            'today': 'f184',      # 今日主力净占比
            '5day': 'f169',       # 5日主力净占比
        }
        
        fid = ranking_fields.get(period, 'f184')
        
        url = f"{self.base_url}/qt/clist/get"
        params = {
            'pn': '1',
            'pz': str(count),
            'po': '1',
            'np': '1',
            'ut': 'bd1d9ddb04089700cf9c27f6f7426281',
            'fltt': '2',
            'invt': '2',
            'fid': fid,
            'fs': 'm:0 t:6,m:0 t:80,m:1 t:2,m:1 t:23',
            'fields': 'f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f15,f16,f17,f18,f20,f21,f23,f24,f25,f22,f11,f62,f184,f66,f69,f72,f75,f78,f81,f84,f87,f204,f205,f164,f165,f124,f169',
            '_': str(int(time.time() * 1000))
        }
        
        period_names = {
            'today': '今日',
            '5day': '5日',
        }
        
        period_name = period_names.get(period, period)
        print(f"正在获取{period_name}主力净占比排名数据...")
        
        data = self._make_request(url, params)
        
        if data and data.get('rc') == 0:
            stock_list = data['data']['diff']
            processed_data = []
            
            for idx, stock in enumerate(stock_list, 1):
                record = {
                    '排名': idx,
                    '股票代码': stock.get('f12', ''),
                    '股票名称': stock.get('f14', ''),
                    '最新价': self._safe_float(stock.get('f2', 0)),
                    '涨跌幅': self._format_percent(stock.get('f3', 0)),
                    f'{period_name}_主力净占比': f"{self._safe_float(stock.get(fid, 0)):.2f}%",
                }
                processed_data.append(record)
            
            df = pd.DataFrame(processed_data)
            print(f"成功获取 {len(df)} 条数据")
            return df
        
        return pd.DataFrame()
    
    # ========================== 主力净流入/流出排行榜 ==========================
    
    def get_main_force_inflow_ranking(self, period="today", count=50, inflow_type="inflow"):
        """
        获取主力净流入/流出排行榜
        
        Args:
            period: 时间周期 'today', '3day', '5day'
            count: 返回数量
            inflow_type: "inflow"净流入, "outflow"净流出
        """
        # 修正：对于流出榜，使用升序排序获取负值最大的（流出最多的）
        sort_desc = True if inflow_type == "inflow" else False
        
        # 获取该周期的字段配置
        fields_config = self.period_fields.get(period, self.period_fields['today'])
        
        # 市场类型映射
        fs = 'm:0 t:6,m:0 t:80,m:1 t:2,m:1 t:23'  # 所有A股
        
        # 构建字段列表 - 包含所有可能周期的主力净流入字段
        base_fields = [
            'f1', 'f2', 'f3', 'f4', 'f5', 'f6', 'f7', 'f8', 'f9', 'f10',
            'f12', 'f13', 'f14', 'f15', 'f16', 'f17', 'f18',
        ]
        
        # 添加主力净流入字段
        money_fields = [fields_config['主力净流入'], fields_config['主力净占比']]
        
        all_fields = base_fields + money_fields
        fields_str = ','.join(all_fields)
        
        url = f"{self.base_url}/qt/clist/get"
        params = {
            'pn': '1',
            'pz': str(count * 2),  # 获取更多数据，因为可能有0值需要过滤
            'po': '1' if sort_desc else '0',  # 排序方向
            'np': '1',
            'ut': 'bd1d9ddb04089700cf9c27f6f7426281',
            'fltt': '2',
            'invt': '2',
            'fid': fields_config['主力净流入'],  # 排序字段
            'fs': fs,
            'fields': fields_str,
            '_': str(int(time.time() * 1000))
        }
        
        period_names = {
            'today': '今日',
            '3day': '3日',
            '5day': '5日'
        }
        
        period_name = period_names.get(period, period)
        inflow_name = "净流入" if inflow_type == "inflow" else "净流出"
        
        print(f"正在获取{period_name}主力{inflow_name}排行榜...")
        
        data = self._make_request(url, params)
        
        if data and data.get('rc') == 0:
            stock_list = data['data']['diff']
            processed_data = []
            
            for stock in stock_list:
                inflow_value = self._safe_float(stock.get(fields_config['主力净流入'], 0))
                
                # 根据流入类型筛选
                if (inflow_type == "inflow" and inflow_value > 0) or \
                   (inflow_type == "outflow" and inflow_value < 0):
                    
                    record = {
                        '股票代码': stock.get('f12', ''),
                        '股票名称': stock.get('f14', ''),
                        '最新价': self._safe_float(stock.get('f2', 0)),
                        '涨跌幅': self._format_percent(stock.get('f3', 0)),
                        f'{period_name}_主力{inflow_name}': inflow_value,
                        f'{period_name}_主力{inflow_name}_显示': self._format_amount(inflow_value),
                        f'{period_name}_主力净占比': f"{self._safe_float(stock.get(fields_config['主力净占比'], 0)):.2f}%",
                    }
                    processed_data.append(record)
            
            df = pd.DataFrame(processed_data)
            
            # 排序并限制数量
            if not df.empty:
                sort_column = f'{period_name}_主力{inflow_name}'
                if sort_column in df.columns:
                    if inflow_type == "inflow":
                        df = df.sort_values(sort_column, ascending=False)
                    else:
                        df = df.sort_values(sort_column, ascending=True)
                
                df = df.head(count)
            
            print(f"成功获取 {len(df)} 条数据")
            return df
        
        return pd.DataFrame()
    
    # ========================== 获取所有周期数据 ==========================
    
    def get_all_periods_data(self, count=50):
        """
        获取所有周期的完整数据（今日、3日、5日）
        """
        print("=" * 80)
        print("开始获取所有周期的完整数据...")
        print("=" * 80)
        
        all_data = {
            '更新时间': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        }
        
        # 定义要获取的所有周期（移除10日数据）
        periods = ['today', '3day', '5day']
        
        # 获取个股所有周期数据
        print("\n获取个股资金流向数据...")
        for period in periods:
            try:
                df = self.get_stock_money_flow(period, count)
                if not df.empty:
                    period_names = {'today': '今日', '3day': '3日', '5day': '5日'}
                    all_data[f'个股_{period_names[period]}_资金流向'] = df
                    print(f"  个股{period_names[period]}数据获取成功 ({len(df)}条)")
                else:
                    print(f"  个股{period}数据为空")
            except Exception as e:
                print(f"  个股{period}数据获取失败: {e}")
        
        # 获取概念板块数据（只获取今日和5日数据，概念无3日数据）
        print("\n获取概念板块资金流向数据...")
        for period in ['today', '5day']:
            try:
                df = self.get_concept_money_flow(period, count)
                if not df.empty:
                    period_names = {'today': '今日', '5day': '5日'}
                    all_data[f'概念_{period_names[period]}_资金流向'] = df
                    print(f"  概念{period_names[period]}数据获取成功 ({len(df)}条)")
                else:
                    print(f"  概念{period}数据为空")
            except Exception as e:
                print(f"  概念{period}数据获取失败: {e}")
        
        # 获取行业板块数据（只获取今日和5日数据，行业无3日数据）
        print("\n获取行业板块资金流向数据...")
        for period in ['today', '5day']:
            try:
                df = self.get_industry_money_flow(period, count)
                if not df.empty:
                    period_names = {'today': '今日', '5day': '5日'}
                    all_data[f'行业_{period_names[period]}_资金流向'] = df
                    print(f"  行业{period_names[period]}数据获取成功 ({len(df)}条)")
                else:
                    print(f"  行业{period}数据为空")
            except Exception as e:
                print(f"  行业{period}数据获取失败: {e}")
        
        # 获取主力净占比排名（今日、5日）
        print("\n获取主力净占比排名数据...")
        for period in ['today', '5day']:
            try:
                df = self.get_main_force_ranking(period, count)
                if not df.empty:
                    period_names = {'today': '今日', '5day': '5日'}
                    all_data[f'主力净占比_{period_names[period]}_排名'] = df
                    print(f"  主力净占比{period_names[period]}数据获取成功 ({len(df)}条)")
                else:
                    print(f"  主力净占比{period}数据为空")
            except Exception as e:
                print(f"  主力净占比{period}数据获取失败: {e}")
        
        # 获取主力净流入排行榜
        print("\n获取主力净流入排行榜...")
        for period in periods:
            try:
                df = self.get_main_force_inflow_ranking(period, count, "inflow")
                if not df.empty:
                    period_names = {'today': '今日', '3day': '3日', '5day': '5日'}
                    all_data[f'主力净流入_{period_names[period]}_榜'] = df
                    print(f"  主力净流入{period_names[period]}数据获取成功 ({len(df)}条)")
                else:
                    print(f"  主力净流入{period}数据为空")
            except Exception as e:
                print(f"  主力净流入{period}数据获取失败: {e}")
        
        # 获取主力净流出排行榜
        print("\n获取主力净流出排行榜...")
        for period in periods:
            try:
                df = self.get_main_force_inflow_ranking(period, count, "outflow")
                if not df.empty:
                    period_names = {'today': '今日', '3day': '3日', '5day': '5日'}
                    all_data[f'主力净流出_{period_names[period]}_榜'] = df
                    print(f"  主力净流出{period_names[period]}数据获取成功 ({len(df)}条)")
                else:
                    print(f"  主力净流出{period}数据为空")
            except Exception as e:
                print(f"  主力净流出{period}数据获取失败: {e}")
        
        print("\n" + "=" * 80)
        print("所有数据获取完成！")
        print("=" * 80)
        
        return all_data
    
    def close(self):
        """关闭会话"""
        self.session.close()


def display_full_dataframe(df, title=""):
    """显示完整的DataFrame（显示所有行）"""
    if df.empty:
        print(f"{title} - 无数据")
        return
    
    print(f"\n{'='*80}")
    print(f"{title}")
    print(f"{'='*80}")
    
    # 设置显示选项，确保显示所有行
    pd.set_option('display.max_rows', None)  # 显示所有行
    pd.set_option('display.max_columns', None)  # 显示所有列
    pd.set_option('display.width', None)  # 不限制显示宽度
    pd.set_option('display.max_colwidth', 20)  # 每列最大宽度
    pd.set_option('display.unicode.east_asian_width', True)  # 支持中文对齐
    
    # 优先显示的重要列
    priority_columns = []
    
    # 根据列名特征选择重要列
    for col in df.columns:
        if any(keyword in col for keyword in ['代码', '名称', '排名', '最新价', '涨跌幅', '主力净流入', '主力净占比', '主力净流入_显示', '主力净流出_显示']):
            if col not in priority_columns:
                priority_columns.append(col)
    
    # 如果重要列不够，添加其他列
    if len(priority_columns) < 8:
        for col in df.columns:
            if col not in priority_columns and len(priority_columns) < 12:
                priority_columns.append(col)
    
    if priority_columns:
        display_df = df[priority_columns]
    else:
        display_df = df
    
    print(display_df.to_string(index=False))
    print(f"\n总记录数: {len(df)} 条")
    
    # 恢复默认显示设置
    pd.reset_option('display.max_rows')
    pd.reset_option('display.max_columns')


def main():
    """主函数"""
    import sys
    import io
    
    if sys.platform.startswith('win'):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    
    print("=" * 80)
    print("东方财富完整资金流向数据采集系统")
    print("支持今日、3日、5日所有周期数据")
    print("每个数据集采集前50名记录，并显示全部")
    print("=" * 80)
    
    # 设置固定参数：大量数据模式，50条记录
    data_count = 50
    print(f"\n数据采集模式: 大量数据（每个数据集{data_count}条记录）")
    print("注意：由于显示全部50条记录，输出可能会很长")
    print("=" * 80)
    
    # 创建数据采集器
    collector = EastMoneyFullDataCollector()
    
    try:
        # 直接获取所有周期数据
        print("\n开始获取所有周期数据...")
        all_data = collector.get_all_periods_data(data_count)
        
        print("\n" + "=" * 80)
        print("数据获取完成！")
        print("=" * 80)
        
        # 显示数据统计
        total_datasets = len([k for k in all_data.keys() if isinstance(all_data[k], pd.DataFrame)])
        total_records = sum([len(all_data[k]) for k in all_data.keys() 
                            if isinstance(all_data[k], pd.DataFrame)])
        
        print(f"\n数据统计:")
        print(f"  数据集总数: {total_datasets}")
        print(f"  总记录条数: {total_records}")
        print(f"  更新时间: {all_data.get('更新时间', '未知')}")
        
        # 按类别显示数据
        categories = {
            '个股资金流向': [k for k in all_data.keys() if '个股_' in k and isinstance(all_data[k], pd.DataFrame)],
            '概念板块资金流向': [k for k in all_data.keys() if '概念_' in k and isinstance(all_data[k], pd.DataFrame)],
            '行业板块资金流向': [k for k in all_data.keys() if '行业_' in k and isinstance(all_data[k], pd.DataFrame)],
            '主力净占比排名': [k for k in all_data.keys() if '主力净占比_' in k and isinstance(all_data[k], pd.DataFrame)],
            '主力净流入排行榜': [k for k in all_data.keys() if '主力净流入_' in k and isinstance(all_data[k], pd.DataFrame)],
            '主力净流出排行榜': [k for k in all_data.keys() if '主力净流出_' in k and isinstance(all_data[k], pd.DataFrame)],
        }
        
        # 显示每个类别的所有数据
        for category_name, data_keys in categories.items():
            if data_keys:
                print(f"\n{'='*80}")
                print(f"{category_name}")
                print(f"{'='*80}")
                
                for key in data_keys:
                    df = all_data[key]
                    if not df.empty:
                        display_full_dataframe(df, key)
        
        # 数据显示完成
        print("\n" + "=" * 80)
        print("所有数据显示完成！")
        print("=" * 80)
        print(f"\n提示: 本次共采集 {total_datasets} 个数据集，{total_records} 条记录")
        print("数据更新时间: ", all_data.get('更新时间', '未知'))
        
    except KeyboardInterrupt:
        print("\n\n用户中断程序")
    except Exception as e:
        print(f"\n程序运行异常: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        collector.close()


if __name__ == "__main__":
    main()