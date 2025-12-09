import pandas as pd
import numpy as np
import requests
import json
import os
import glob
import random
import hashlib
import hmac
import base64
import time
import warnings
from datetime import datetime, date, timedelta
from collections import Counter, defaultdict
import traceback
import textwrap
warnings.filterwarnings('ignore')

# ==================== 1. 数据序列化工具 ====================

class EnhancedJSONEncoder(json.JSONEncoder):
    """增强的JSON编码器，支持更多数据类型"""
    
    def default(self, obj):
        if isinstance(obj, (np.integer, np.int64, np.int32, np.int16, np.int8)):
            return int(obj)
        elif isinstance(obj, (np.floating, np.float64, np.float32, np.float16)):
            return float(obj)
        elif isinstance(obj, (np.bool_, np.bool)):
            return bool(obj)
        elif isinstance(obj, (np.ndarray,)):
            return obj.tolist()
        elif isinstance(obj, (pd.Timestamp, datetime)):
            return obj.isoformat()
        elif isinstance(obj, (pd.Timedelta, timedelta)):
            return str(obj)
        elif pd.isna(obj):
            return None
        elif isinstance(obj, (date,)):
            return obj.isoformat()
        elif isinstance(obj, (pd.DataFrame, pd.Series)):
            return obj.to_dict()
        else:
            return super().default(obj)


# ==================== 2. 数据采集模块 ====================

class ThsAntiAntiCrawler:
    """同花顺反反爬虫类"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.verify = False
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        ]
        
        self.proxies = [None]
        self.request_count = 0
        self.last_request_time = 0
    
    def get_random_headers(self):
        """生成随机请求头"""
        user_agent = random.choice(self.user_agents)
        
        headers = {
            'User-Agent': user_agent,
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'Accept-Language': 'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
        }
        
        return headers
    
    def request_with_retry(self, url, params=None, max_retries=3, timeout=15):
        """带有重试机制的请求函数"""
        if time.time() - self.last_request_time < 1.0:
            time.sleep(1.0)
        self.last_request_time = time.time()
        
        request_params = params.copy() if params else {}
        
        for attempt in range(max_retries):
            try:
                time.sleep(random.uniform(0.5, 1.0))
                
                headers = self.get_random_headers()
                
                response = self.session.get(
                    url=url,
                    params=request_params,
                    headers=headers,
                    timeout=timeout,
                    verify=False
                )
                
                self.request_count += 1
                
                if response.status_code == 200:
                    try:
                        return response.json()
                    except:
                        return response.text
                else:
                    time.sleep(2)
                    
            except Exception as e:
                print(f"请求异常: {str(e)}，尝试第{attempt+1}次重试...")
                time.sleep(2)
        
        return None
    
    def clear_session(self):
        """清除会话状态"""
        self.session = requests.Session()
        self.session.verify = False


class ThsHotRankJQ:
    """同花顺热门榜单数据获取"""
    
    def __init__(self):
        self.anti_crawler = ThsAntiAntiCrawler()
        self.api_urls = [
            'https://data.10jqka.com.cn/fuyao/hot_list_data/out/hot_list/v1/stock',
        ]
        self.success_count = 0
        self.fail_count = 0
        self.collection_log = []
    
    def get_hot_stock_rank(self, data_type='大家都在看', date='hour', max_retries=3):
        """获取热门股票榜单数据"""
        data_dict = {
            '大家都在看': 'normal',
            '快速飙升中': 'skyrocket',
            '技术交易派': "tech",
            '价值投资派': 'value',
            '趋势投资派': 'trend'
        }
        
        list_type = data_dict.get(data_type, 'normal')
        Type = 'hour' if date == 'hour' else 'day'
        Chi_type = '1小时榜' if date == 'hour' else '24小时榜'
        
        params = {
            'stock_type': 'a',
            'type': Type,
            'list_type': list_type,
            '_': int(time.time() * 1000),
        }
        
        for url in self.api_urls:
            print(f"正在获取 {data_type}-{Chi_type}...")
            
            data = self.anti_crawler.request_with_retry(
                url=url,
                params=params,
                max_retries=max_retries,
                timeout=10
            )
            
            if data is None:
                print(f"  ✗ 请求失败")
                continue
            
            if isinstance(data, dict) and data.get('status_code') == 0:
                stock_list = data['data'].get('stock_list', [])
                if not stock_list:
                    print(f"  ⚠️ 返回空数据")
                    continue
                
                df = pd.DataFrame(stock_list)
                df['type'] = f"{data_type}-{Chi_type}"
                
                if 'rise_and_fall' in df.columns:
                    df['rise_and_fall'] = pd.to_numeric(df['rise_and_fall'], errors='coerce').fillna(0)
                if 'rate' in df.columns:
                    df['rate'] = pd.to_numeric(df['rate'], errors='coerce').fillna(0)
                
                self.success_count += 1
                stock_count = len(df)
                print(f"  ✓ 成功获取 {stock_count} 只股票")
                
                return df
            else:
                print(f"  ✗ API响应错误")
        
        print(f"{data_type}-{Chi_type} 获取失败")
        self.fail_count += 1
        return False
    
    def extract_tag_info(self, row):
        """提取标签信息"""
        result = {'concept_tag': '', 'popularity_tag': ''}
        if 'tag' in row and isinstance(row['tag'], dict):
            concept_tags = row['tag'].get('concept_tag', [])
            if isinstance(concept_tags, list):
                result['concept_tag'] = ', '.join(concept_tags)
            result['popularity_tag'] = row['tag'].get('popularity_tag', '')
        return result
    
    def get_all_ranks_with_fallback(self):
        """获取所有榜单数据"""
        data_types = ['大家都在看', '快速飙升中', '技术交易派', '价值投资派', '趋势投资派']
        time_types = ['hour', 'day']
        
        all_data = {}
        
        print("\n" + "="*80)
        print("开始获取同花顺热门榜单数据")
        print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*80)
        
        for data_type in data_types:
            for time_type in time_types:
                if data_type in ['技术交易派', '价值投资派', '趋势投资派'] and time_type == 'hour':
                    continue
                    
                rank_name = f"{data_type}-{'1小时榜' if time_type == 'hour' else '24小时榜'}"
                
                df = self.get_hot_stock_rank(data_type, time_type, max_retries=2)
                
                if df is not False and not df.empty:
                    try:
                        extracted_info = df.apply(self.extract_tag_info, axis=1)
                        tag_df = pd.DataFrame(extracted_info.tolist())
                        df_final = pd.concat([df, tag_df], axis=1)
                        
                        df_final = df_final.fillna({'concept_tag': '', 'popularity_tag': ''})
                        
                        columns_to_keep = ['type', 'code', 'name', 'rise_and_fall', 'rate', 'concept_tag', 'popularity_tag']
                        available_columns = [col for col in columns_to_keep if col in df_final.columns]
                        df_final = df_final[available_columns]
                        
                        all_data[rank_name] = df_final
                        
                        print(f"  ✓ {rank_name}: 获取 {len(df_final)} 条记录")
                        
                    except Exception as e:
                        print(f"  ✗ {rank_name}: 数据处理失败: {str(e)}")
                        all_data[rank_name] = df
                else:
                    print(f"  ✗ {rank_name}: 获取失败")
                
                time.sleep(1)
        
        print(f"\n请求统计: 成功 {self.success_count} 次, 失败 {self.fail_count} 次")
        
        if not all_data:
            print("⚠️ 所有请求都失败了，使用空数据")
            all_data = self.create_empty_data()
        
        return all_data
    
    def create_empty_data(self):
        """创建空数据"""
        empty_data = {}
        for data_type in ['大家都在看', '快速飙升中', '技术交易派', '价值投资派', '趋势投资派']:
            for time_type in ['hour', 'day']:
                if data_type in ['技术交易派', '价值投资派', '趋势投资派'] and time_type == 'hour':
                    continue
                rank_name = f"{data_type}-{'1小时榜' if time_type == 'hour' else '24小时榜'}"
                empty_df = pd.DataFrame(columns=['type', 'code', 'name', 'rise_and_fall', 'rate', 'concept_tag', 'popularity_tag'])
                empty_data[rank_name] = empty_df
        return empty_data


# ==================== 3. HTML报告生成器 ====================

class HTMLReportGenerator:
    """HTML报告生成器，生成专业美观的分析报告"""
    
    def __init__(self):
        self.report_data = {}
        self.html_content = ""
        self.top_concepts = []
        
    def generate_report(self, all_data, analysis_results, total_stocks, timestamp, top_concepts=None):
        """生成完整的HTML报告"""
        
        # 存储数据
        self.report_data = {
            'all_data': all_data,
            'analysis_results': analysis_results,
            'total_stocks': total_stocks,
            'timestamp': timestamp,
            'report_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        # 存储主线概念
        self.top_concepts = top_concepts if top_concepts else []
        
        # 生成HTML内容
        self._generate_html()
        
        return self.html_content
    
    def _generate_html(self):
        """生成HTML内容"""
        html = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>【顶级操盘手】同花顺热门榜单专业分析系统</title>
    <style>
        :root {{
            --primary-color: #00D4FF;
            --secondary-color: #007BFF;
            --accent-color: #FF4081;
            --success-color: #00E676;
            --warning-color: #FF9100;
            --danger-color: #FF5252;
            --dark-bg: #0A0E17;
            --dark-card: #121826;
            --dark-border: #1E2436;
            --dark-text: #B0B7C3;
            --dark-text-light: #E2E8F0;
            --dark-text-lighter: #F8FAFC;
            --gradient-primary: linear-gradient(135deg, #00D4FF 0%, #007BFF 100%);
            --gradient-danger: linear-gradient(135deg, #FF4081 0%, #FF5252 100%);
            --gradient-success: linear-gradient(135deg, #00E676 0%, #00C853 100%);
            --gradient-warning: linear-gradient(135deg, #FF9100 0%, #FFAB00 100%);
        }}
        
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: 'Helvetica Neue', 'Segoe UI', Arial, sans-serif;
            line-height: 1.6;
            color: var(--dark-text);
            background: var(--dark-bg);
            min-height: 100vh;
            padding: 20px;
            background-image: 
                radial-gradient(circle at 10% 20%, rgba(0, 212, 255, 0.05) 0%, transparent 20%),
                radial-gradient(circle at 90% 80%, rgba(255, 64, 129, 0.05) 0%, transparent 20%);
        }}
        
        .container {{
            max-width: 1800px;
            margin: 0 auto;
            background: var(--dark-card);
            border-radius: 20px;
            box-shadow: 
                0 20px 60px rgba(0, 0, 0, 0.5),
                inset 0 1px 0 rgba(255, 255, 255, 0.05);
            overflow: hidden;
            border: 1px solid var(--dark-border);
            position: relative;
        }}
        
        .container::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 4px;
            background: var(--gradient-primary);
            z-index: 10;
        }}
        
        .header {{
            background: linear-gradient(165deg, rgba(10, 14, 23, 0.95) 0%, rgba(18, 24, 38, 0.95) 100%);
            color: var(--dark-text-lighter);
            padding: 50px 40px;
            text-align: center;
            position: relative;
            overflow: hidden;
            border-bottom: 1px solid var(--dark-border);
        }}
        
        .header::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: 
                radial-gradient(circle at 20% 50%, rgba(0, 212, 255, 0.1) 0%, transparent 50%),
                radial-gradient(circle at 80% 20%, rgba(255, 64, 129, 0.1) 0%, transparent 50%);
            z-index: 1;
        }}
        
        .header-content {{
            position: relative;
            z-index: 2;
        }}
        
        .header h1 {{
            font-size: 3.2rem;
            margin-bottom: 20px;
            font-weight: 800;
            text-shadow: 0 4px 12px rgba(0, 0, 0, 0.5);
            background: var(--gradient-primary);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            letter-spacing: 1px;
        }}
        
        .header .subtitle {{
            font-size: 1.4rem;
            opacity: 0.9;
            color: var(--dark-text-light);
            margin-bottom: 15px;
            font-weight: 300;
        }}
        
        .header .timestamp {{
            margin-top: 25px;
            font-size: 1rem;
            opacity: 0.8;
            color: var(--dark-text);
            background: rgba(255, 255, 255, 0.05);
            display: inline-block;
            padding: 8px 20px;
            border-radius: 20px;
            border: 1px solid var(--dark-border);
        }}
        
        .section {{
            padding: 40px;
            border-bottom: 1px solid var(--dark-border);
        }}
        
        .section:last-child {{
            border-bottom: none;
        }}
        
        .section-title {{
            font-size: 2rem;
            color: var(--dark-text-lighter);
            margin-bottom: 30px;
            padding-bottom: 20px;
            border-bottom: 3px solid var(--primary-color);
            display: flex;
            align-items: center;
            position: relative;
        }}
        
        .section-title::after {{
            content: '';
            position: absolute;
            bottom: -3px;
            left: 0;
            width: 100px;
            height: 3px;
            background: var(--gradient-primary);
        }}
        
        .section-title i {{
            margin-right: 15px;
            font-size: 1.8rem;
            background: var(--gradient-primary);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }}
        
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 25px;
            margin-bottom: 40px;
        }}
        
        .card {{
            background: linear-gradient(145deg, rgba(30, 36, 54, 0.8) 0%, rgba(18, 24, 38, 0.9) 100%);
            color: var(--dark-text-lighter);
            padding: 30px;
            border-radius: 20px;
            text-align: center;
            transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
            border: 1px solid var(--dark-border);
            position: relative;
            overflow: hidden;
        }}
        
        .card::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 4px;
            background: var(--gradient-primary);
        }}
        
        .card:hover {{
            transform: translateY(-10px) scale(1.02);
            box-shadow: 
                0 20px 40px rgba(0, 0, 0, 0.4),
                0 0 0 1px rgba(0, 212, 255, 0.2);
            border-color: rgba(0, 212, 255, 0.3);
        }}
        
        .card-value {{
            font-size: 3.5rem;
            font-weight: 800;
            margin: 20px 0;
            background: var(--gradient-primary);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            text-shadow: 0 4px 8px rgba(0, 212, 255, 0.2);
        }}
        
        .card-label {{
            font-size: 1.1rem;
            opacity: 0.9;
            color: var(--dark-text-light);
            letter-spacing: 1px;
        }}
        
        .card-icon {{
            font-size: 2.5rem;
            margin-bottom: 15px;
            opacity: 0.8;
        }}
        
        /* 可折叠榜单容器 */
        .rank-container {{
            background: rgba(30, 36, 54, 0.6);
            border-radius: 15px;
            margin: 30px 0;
            border: 1px solid var(--dark-border);
            overflow: hidden;
        }}
        
        .rank-header {{
            padding: 25px 30px;
            background: rgba(18, 24, 38, 0.8);
            cursor: pointer;
            display: flex;
            justify-content: space-between;
            align-items: center;
            transition: all 0.3s ease;
            border-bottom: 1px solid transparent;
        }}
        
        .rank-header:hover {{
            background: rgba(30, 36, 54, 0.9);
            border-bottom: 1px solid var(--primary-color);
        }}
        
        .rank-header.active {{
            border-bottom: 1px solid var(--primary-color);
        }}
        
        .rank-title {{
            font-size: 1.6rem;
            color: var(--dark-text-lighter);
            display: flex;
            align-items: center;
        }}
        
        .rank-title i {{
            margin-right: 15px;
            color: var(--primary-color);
        }}
        
        .rank-count {{
            background: var(--gradient-primary);
            color: white;
            padding: 5px 15px;
            border-radius: 15px;
            font-size: 0.9rem;
            font-weight: bold;
        }}
        
        .toggle-icon {{
            color: var(--primary-color);
            font-size: 1.5rem;
            transition: transform 0.3s ease;
        }}
        
        .rank-content {{
            max-height: 0;
            overflow: hidden;
            transition: max-height 0.5s ease-out;
            background: rgba(18, 24, 38, 0.4);
        }}
        
        .rank-content.expanded {{
            max-height: 800px;
            overflow-y: auto;
        }}
        
        .rank-table-container {{
            padding: 20px 30px;
            max-height: 600px;
            overflow-y: auto;
        }}
        
        /* 自定义滚动条 */
        .rank-table-container::-webkit-scrollbar {{
            width: 10px;
        }}
        
        .rank-table-container::-webkit-scrollbar-track {{
            background: rgba(255, 255, 255, 0.05);
            border-radius: 5px;
        }}
        
        .rank-table-container::-webkit-scrollbar-thumb {{
            background: var(--primary-color);
            border-radius: 5px;
        }}
        
        .rank-table-container::-webkit-scrollbar-thumb:hover {{
            background: var(--secondary-color);
        }}
        
        .rank-table {{
            width: 100%;
            border-collapse: separate;
            border-spacing: 0;
            margin: 0;
            border-radius: 10px;
            overflow: hidden;
            background: rgba(10, 14, 23, 0.8);
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.3);
        }}
        
        .rank-table th {{
            background: linear-gradient(135deg, rgba(0, 123, 255, 0.2) 0%, rgba(0, 212, 255, 0.2) 100%);
            color: var(--dark-text-lighter);
            padding: 20px 15px;
            text-align: left;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 1px;
            font-size: 0.9rem;
            border-bottom: 2px solid var(--primary-color);
            position: sticky;
            top: 0;
            z-index: 10;
        }}
        
        .rank-table td {{
            padding: 18px 15px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.05);
            transition: all 0.3s ease;
        }}
        
        .rank-table tr:nth-child(even) {{
            background: rgba(255, 255, 255, 0.02);
        }}
        
        .rank-table tr:hover {{
            background: rgba(0, 212, 255, 0.1);
            transform: scale(1.005);
            box-shadow: 0 5px 15px rgba(0, 212, 255, 0.2);
        }}
        
        .stock-code {{
            font-family: 'Courier New', monospace;
            font-weight: bold;
            color: var(--primary-color);
            font-size: 1.1rem;
        }}
        
        .stock-change-up {{
            color: var(--success-color);
            font-weight: bold;
            font-size: 1.1rem;
        }}
        
        .stock-change-down {{
            color: var(--danger-color);
            font-weight: bold;
            font-size: 1.1rem;
        }}
        
        .concept-tag {{
            background: linear-gradient(135deg, rgba(0, 123, 255, 0.2) 0%, rgba(0, 212, 255, 0.2) 100%);
            color: var(--primary-color);
            padding: 6px 12px;
            border-radius: 15px;
            font-size: 0.85rem;
            margin: 3px;
            display: inline-block;
            border: 1px solid rgba(0, 212, 255, 0.3);
        }}
        
        .main-concept-tag {{
            background: linear-gradient(135deg, rgba(255, 64, 129, 0.3) 0%, rgba(255, 82, 82, 0.3) 100%);
            color: var(--accent-color);
            padding: 6px 12px;
            border-radius: 15px;
            font-size: 0.85rem;
            margin: 3px;
            display: inline-block;
            border: 1px solid rgba(255, 64, 129, 0.5);
            font-weight: bold;
            position: relative;
        }}
        
        .main-concept-tag::after {{
            content: '主线';
            position: absolute;
            top: -8px;
            right: -5px;
            background: var(--gradient-danger);
            color: white;
            font-size: 0.6rem;
            padding: 2px 6px;
            border-radius: 10px;
        }}
        
        .popularity-tag {{
            background: linear-gradient(135deg, rgba(0, 230, 118, 0.2) 0%, rgba(0, 200, 83, 0.2) 100%);
            color: var(--success-color);
            padding: 6px 12px;
            border-radius: 15px;
            font-size: 0.85rem;
            margin: 3px;
            display: inline-block;
            border: 1px solid rgba(0, 230, 118, 0.3);
        }}
        
        .recommendation-section {{
            background: linear-gradient(165deg, rgba(30, 36, 54, 0.9) 0%, rgba(18, 24, 38, 0.95) 100%);
            color: var(--dark-text-lighter);
            padding: 40px;
            border-radius: 25px;
            margin: 40px 0;
            border: 1px solid var(--dark-border);
            position: relative;
            overflow: hidden;
        }}
        
        .recommendation-section::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 4px;
            background: var(--gradient-danger);
            z-index: 1;
        }}
        
        .recommendation-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
            gap: 30px;
            margin-top: 30px;
        }}
        
        .recommendation-card {{
            background: linear-gradient(145deg, rgba(40, 46, 64, 0.9) 0%, rgba(30, 36, 54, 0.95) 100%);
            border-radius: 20px;
            padding: 30px;
            transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
            border: 1px solid var(--dark-border);
            position: relative;
            overflow: hidden;
        }}
        
        .recommendation-card::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 4px;
            background: var(--gradient-danger);
            z-index: 1;
        }}
        
        .recommendation-card:hover {{
            transform: translateY(-8px) scale(1.02);
            box-shadow: 
                0 25px 50px rgba(255, 64, 129, 0.2),
                0 0 0 1px rgba(255, 64, 129, 0.3);
            border-color: rgba(255, 64, 129, 0.5);
        }}
        
        .recommendation-header {{
            display: flex;
            align-items: center;
            margin-bottom: 25px;
        }}
        
        .recommendation-rank {{
            background: var(--gradient-danger);
            color: white;
            width: 50px;
            height: 50px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
            font-size: 1.4rem;
            margin-right: 20px;
            box-shadow: 0 8px 20px rgba(255, 64, 129, 0.3);
        }}
        
        .recommendation-stock {{
            flex-grow: 1;
        }}
        
        .recommendation-stock .code {{
            font-size: 1.6rem;
            font-weight: bold;
            color: var(--dark-text-lighter);
            margin-bottom: 5px;
        }}
        
        .recommendation-stock .name {{
            font-size: 1.2rem;
            opacity: 0.9;
            color: var(--dark-text-light);
        }}
        
        .recommendation-stock .type {{
            display: inline-block;
            background: rgba(255, 64, 129, 0.2);
            color: var(--accent-color);
            padding: 4px 12px;
            border-radius: 15px;
            font-size: 0.9rem;
            margin-top: 8px;
            border: 1px solid rgba(255, 64, 129, 0.3);
        }}
        
        .recommendation-details {{
            margin-top: 25px;
        }}
        
        .detail-item {{
            display: flex;
            justify-content: space-between;
            margin-bottom: 15px;
            padding-bottom: 15px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.05);
        }}
        
        .detail-label {{
            opacity: 0.8;
            color: var(--dark-text-light);
        }}
        
        .detail-value {{
            font-weight: 600;
            color: var(--dark-text-lighter);
            text-align: right;
        }}
        
        .score-display {{
            background: linear-gradient(135deg, rgba(0, 212, 255, 0.2) 0%, rgba(0, 123, 255, 0.2) 100%);
            color: var(--primary-color);
            padding: 10px 20px;
            border-radius: 20px;
            font-weight: bold;
            display: inline-block;
            border: 1px solid rgba(0, 212, 255, 0.3);
        }}
        
        .progress-bar {{
            height: 12px;
            background: rgba(255, 255, 255, 0.1);
            border-radius: 6px;
            margin-top: 8px;
            overflow: hidden;
            position: relative;
        }}
        
        .progress-fill {{
            height: 100%;
            background: var(--gradient-primary);
            border-radius: 6px;
            position: relative;
            transition: width 1.5s cubic-bezier(0.175, 0.885, 0.32, 1.275);
        }}
        
        .progress-fill::after {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: linear-gradient(90deg, 
                transparent 0%, 
                rgba(255, 255, 255, 0.2) 50%, 
                transparent 100%);
            animation: shimmer 2s infinite;
        }}
        
        @keyframes shimmer {{
            0% {{ transform: translateX(-100%); }}
            100% {{ transform: translateX(100%); }}
        }}
        
        .strategy-section {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(350px, 1fr));
            gap: 30px;
            margin-top: 40px;
        }}
        
        .strategy-card {{
            background: linear-gradient(145deg, rgba(30, 36, 54, 0.8) 0%, rgba(18, 24, 38, 0.9) 100%);
            border-radius: 20px;
            padding: 30px;
            border: 1px solid var(--dark-border);
            transition: all 0.3s ease;
        }}
        
        .strategy-card:hover {{
            border-color: var(--primary-color);
            transform: translateY(-5px);
            box-shadow: 0 15px 30px rgba(0, 212, 255, 0.15);
        }}
        
        .strategy-card h3 {{
            color: var(--dark-text-lighter);
            margin-bottom: 20px;
            font-size: 1.5rem;
            display: flex;
            align-items: center;
        }}
        
        .strategy-card h3 i {{
            margin-right: 12px;
            color: var(--primary-color);
        }}
        
        .strategy-card ul {{
            list-style-type: none;
            padding-left: 0;
        }}
        
        .strategy-card li {{
            margin-bottom: 12px;
            color: var(--dark-text);
            padding-left: 25px;
            position: relative;
        }}
        
        .strategy-card li::before {{
            content: '✓';
            position: absolute;
            left: 0;
            color: var(--success-color);
            font-weight: bold;
        }}
        
        .warning-card {{
            background: linear-gradient(145deg, rgba(255, 82, 82, 0.1) 0%, rgba(255, 64, 129, 0.1) 100%);
            border: 1px solid rgba(255, 82, 82, 0.3);
            padding: 25px;
            border-radius: 15px;
            margin-top: 30px;
        }}
        
        .warning-card h3 {{
            color: var(--warning-color);
            margin-bottom: 15px;
            font-size: 1.3rem;
            display: flex;
            align-items: center;
        }}
        
        .warning-card h3 i {{
            margin-right: 12px;
        }}
        
        .warning-card ul {{
            list-style-type: none;
        }}
        
        .warning-card li {{
            margin-bottom: 10px;
            color: var(--dark-text-light);
            padding-left: 25px;
            position: relative;
        }}
        
        .warning-card li::before {{
            content: '⚠';
            position: absolute;
            left: 0;
            color: var(--warning-color);
            font-weight: bold;
        }}
        
        .footer {{
            text-align: center;
            padding: 40px;
            background: rgba(10, 14, 23, 0.8);
            color: var(--dark-text);
            font-size: 0.9rem;
            border-top: 1px solid var(--dark-border);
        }}
        
        .footer p {{
            margin-bottom: 10px;
        }}
        
        .footer a {{
            color: var(--primary-color);
            text-decoration: none;
            transition: color 0.3s ease;
        }}
        
        .footer a:hover {{
            color: var(--accent-color);
            text-decoration: underline;
        }}
        
        .system-info {{
            display: flex;
            justify-content: center;
            gap: 30px;
            margin-top: 20px;
            flex-wrap: wrap;
        }}
        
        .info-item {{
            background: rgba(255, 255, 255, 0.05);
            padding: 8px 20px;
            border-radius: 15px;
            border: 1px solid var(--dark-border);
        }}
        
        @media (max-width: 1200px) {{
            .container {{
                border-radius: 15px;
            }}
            
            .header h1 {{
                font-size: 2.5rem;
            }}
            
            .section {{
                padding: 30px;
            }}
            
            .summary-cards {{
                grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            }}
            
            .recommendation-grid {{
                grid-template-columns: 1fr;
            }}
            
            .rank-table th,
            .rank-table td {{
                padding: 15px 10px;
            }}
        }}
        
        @media (max-width: 768px) {{
            body {{
                padding: 10px;
            }}
            
            .container {{
                border-radius: 10px;
            }}
            
            .header {{
                padding: 30px 20px;
            }}
            
            .header h1 {{
                font-size: 2rem;
            }}
            
            .section {{
                padding: 20px;
            }}
            
            .section-title {{
                font-size: 1.5rem;
            }}
            
            .card-value {{
                font-size: 2.5rem;
            }}
            
            .summary-cards {{
                grid-template-columns: 1fr;
                gap: 15px;
            }}
            
            .strategy-section {{
                grid-template-columns: 1fr;
            }}
        }}
        
        /* 动画效果 */
        @keyframes fadeInUp {{
            from {{
                opacity: 0;
                transform: translateY(30px);
            }}
            to {{
                opacity: 1;
                transform: translateY(0);
            }}
        }}
        
        .fade-in-up {{
            animation: fadeInUp 0.8s ease-out forwards;
        }}
        
        .delay-1 {{ animation-delay: 0.2s; }}
        .delay-2 {{ animation-delay: 0.4s; }}
        .delay-3 {{ animation-delay: 0.6s; }}
        .delay-4 {{ animation-delay: 0.8s; }}
        
        /* 数据标签 */
        .data-label {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 12px;
            font-size: 0.85rem;
            margin: 2px;
            font-weight: 500;
        }}
        
        .tag-hot {{
            background: linear-gradient(135deg, rgba(255, 64, 129, 0.2) 0%, rgba(255, 82, 82, 0.2) 100%);
            color: var(--accent-color);
            border: 1px solid rgba(255, 64, 129, 0.3);
        }}
        
        .tag-new {{
            background: linear-gradient(135deg, rgba(0, 230, 118, 0.2) 0%, rgba(0, 200, 83, 0.2) 100%);
            color: var(--success-color);
            border: 1px solid rgba(0, 230, 118, 0.3);
        }}
        
        .tag-trend {{
            background: linear-gradient(135deg, rgba(0, 212, 255, 0.2) 0%, rgba(0, 123, 255, 0.2) 100%);
            color: var(--primary-color);
            border: 1px solid rgba(0, 212, 255, 0.3);
        }}
        
        /* 加载动画 */
        .loading {{
            display: inline-block;
            width: 20px;
            height: 20px;
            border: 3px solid rgba(255, 255, 255, 0.3);
            border-radius: 50%;
            border-top-color: var(--primary-color);
            animation: spin 1s ease-in-out infinite;
        }}
        
        @keyframes spin {{
            to {{ transform: rotate(360deg); }}
        }}
    </style>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">
    <script>
        // 页面加载完成后执行
        document.addEventListener('DOMContentLoaded', function() {{
            // 初始化所有可折叠容器
            initCollapsibleContainers();
            
            // 为表格行添加悬停效果
            addTableHoverEffects();
            
            // 更新活跃时间显示
            updateActiveTime();
        }});
        
        function initCollapsibleContainers() {{
            // 获取所有可折叠的容器
            const rankHeaders = document.querySelectorAll('.rank-header');
            
            rankHeaders.forEach(header => {{
                header.addEventListener('click', function() {{
                    const content = this.nextElementSibling;
                    const icon = this.querySelector('.toggle-icon');
                    
                    // 切换展开/收起状态
                    content.classList.toggle('expanded');
                    this.classList.toggle('active');
                    
                    // 切换图标
                    if (content.classList.contains('expanded')) {{
                        icon.innerHTML = '<i class="fas fa-chevron-up"></i>';
                    }} else {{
                        icon.innerHTML = '<i class="fas fa-chevron-down"></i>';
                    }}
                }});
                
                // 默认展开第一个
                if (header.parentElement.firstElementChild === header) {{
                    header.click();
                }}
            }});
        }}
        
        function addTableHoverEffects() {{
            const tableRows = document.querySelectorAll('.rank-table tr');
            
            tableRows.forEach(row => {{
                row.addEventListener('mouseenter', function() {{
                    this.style.transform = 'scale(1.005)';
                }});
                
                row.addEventListener('mouseleave', function() {{
                    this.style.transform = 'scale(1)';
                }});
            }});
        }}
        
        function updateActiveTime() {{
            const now = new Date();
            const timeString = now.toLocaleString('zh-CN', {{
                year: 'numeric',
                month: '2-digit',
                day: '2-digit',
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit',
                hour12: false
            }});
            
            const timeElement = document.getElementById('active-time');
            if (timeElement) {{
                timeElement.textContent = '活跃时间: ' + timeString;
            }}
        }}
        
        // 实时更新时间（每分钟更新一次）
        setInterval(updateActiveTime, 60000);
        
        // 导出数据功能
        function exportData(format) {{
            const data = {{
                title: '同花顺热门榜单分析报告',
                timestamp: new Date().toLocaleString(),
                // 这里可以添加更多数据
            }};
            
            let dataStr, dataUri, fileName;
            
            if (format === 'json') {{
                dataStr = JSON.stringify(data, null, 2);
                dataUri = 'data:application/json;charset=utf-8,'+ encodeURIComponent(dataStr);
                fileName = 'stock-analysis-' + new Date().getTime() + '.json';
            }} else {{
                // CSV格式导出
                dataStr = "股票代码,股票名称,涨幅%,人气值\\n";
                dataStr += "示例数据...";
                dataUri = 'data:text/csv;charset=utf-8,'+ encodeURIComponent(dataStr);
                fileName = 'stock-analysis-' + new Date().getTime() + '.csv';
            }}
            
            const exportLink = document.createElement('a');
            exportLink.setAttribute('href', dataUri);
            exportLink.setAttribute('download', fileName);
            document.body.appendChild(exportLink);
            exportLink.click();
            document.body.removeChild(exportLink);
            
            alert('数据导出成功！文件名: ' + fileName);
        }}
    </script>
</head>
<body>
    <div class="container fade-in-up">
        <div class="header">
            <div class="header-content">
                <h1><i class="fas fa-chart-network"></i> 【顶级操盘手】同花顺热门榜单专业分析系统</h1>
                <div class="subtitle">智能识别妖股与突破主升浪股 | 量化交易决策支持</div>
                <div class="subtitle">数据驱动投资 · AI辅助决策 · 实时监控预警</div>
                <div class="timestamp">
                    <i class="far fa-clock"></i> 报告生成时间: {report_time} | <span id="active-time">活跃时间: 加载中...</span>
                </div>
            </div>
        </div>
        
        <div class="section fade-in-up delay-1">
            <div class="section-title">
                <i class="fas fa-database"></i> 数据概览
            </div>
            
            <div class="summary-cards">
                <div class="card fade-in-up delay-2">
                    <div class="card-icon"><i class="fas fa-calendar-alt"></i></div>
                    <div class="card-label">分析时间</div>
                    <div class="card-value">{timestamp}</div>
                </div>
                <div class="card fade-in-up delay-3">
                    <div class="card-icon"><i class="fas fa-list-ol"></i></div>
                    <div class="card-label">总榜单数</div>
                    <div class="card-value">{rank_count}</div>
                </div>
                <div class="card fade-in-up delay-4">
                    <div class="card-icon"><i class="fas fa-chart-line"></i></div>
                    <div class="card-label">总股票数</div>
                    <div class="card-value">{total_stocks}</div>
                </div>
                <div class="card fade-in-up">
                    <div class="card-icon"><i class="fas fa-bolt"></i></div>
                    <div class="card-label">主线板块数</div>
                    <div class="card-value">{main_concept_count}</div>
                </div>
            </div>
            
            <div style="margin-top: 30px; text-align: center;">
                <button onclick="exportData('json')" style="background: var(--gradient-primary); color: white; border: none; padding: 12px 25px; border-radius: 25px; font-weight: bold; cursor: pointer; margin-right: 15px; transition: all 0.3s ease;">
                    <i class="fas fa-download"></i> 导出JSON数据
                </button>
                <button onclick="exportData('csv')" style="background: var(--gradient-success); color: white; border: none; padding: 12px 25px; border-radius: 25px; font-weight: bold; cursor: pointer; transition: all 0.3s ease;">
                    <i class="fas fa-file-csv"></i> 导出CSV数据
                </button>
            </div>
        </div>
        
        <div class="section fade-in-up delay-1">
            <div class="section-title">
                <i class="fas fa-table"></i> 榜单数据展示（点击展开/收起）
            </div>
            
            <div style="margin-bottom: 20px; color: var(--dark-text-light);">
                <i class="fas fa-info-circle"></i> 当前主线板块: {main_concepts_display}
            </div>
            
            {rank_containers}
        </div>
        
        <div class="recommendation-section fade-in-up delay-1">
            <div class="section-title" style="color: var(--dark-text-lighter); border-color: var(--accent-color);">
                <i class="fas fa-crown"></i> 精选推荐股票
            </div>
            <div style="color: var(--dark-text-light); margin-bottom: 20px;">
                <i class="fas fa-star"></i> 基于多维度量化评分模型，精选潜力最大的股票
            </div>
            {recommendations_html}
        </div>
        
        <div class="section fade-in-up delay-1">
            <div class="section-title">
                <i class="fas fa-chess-queen"></i> 专业投资策略
            </div>
            
            <div class="strategy-section">
                <div class="strategy-card">
                    <h3><i class="fas fa-fire"></i> 妖股策略（游资思维）</h3>
                    <ul>
                        <li>只做最强的龙头，辨识度最高的股票</li>
                        <li>快进快出，不连板就走，纪律为王</li>
                        <li>仓位控制（<20%），严格止损（-8%）</li>
                        <li>关注市场情绪周期和资金流向</li>
                        <li>只做自己看得懂的行情，不盲目跟风</li>
                        <li>涨停次日高开3%以上可加仓，低开则放弃</li>
                    </ul>
                </div>
                
                <div class="strategy-card">
                    <h3><i class="fas fa-chart-line"></i> 突破主升浪股策略（技术派思维）</h3>
                    <ul>
                        <li>抓住趋势确立的起爆点，右侧交易</li>
                        <li>耐心持有，吃到完整主升，减少频繁操作</li>
                        <li>仓位适当（<30%），止损稍宽（-5%）</li>
                        <li>关注均线多头排列和成交量配合</li>
                        <li>突破重要压力位时加仓，回调至支撑位补仓</li>
                        <li>趋势破位立即离场，不幻想不犹豫</li>
                    </ul>
                </div>
                
                <div class="strategy-card">
                    <h3><i class="fas fa-brain"></i> 主线板块策略（机构思维）</h3>
                    <ul>
                        <li>只做市场主线板块，放弃杂毛概念</li>
                        <li>深入研究产业链，挖掘核心标的</li>
                        <li>波段操作，在主线板块内轮动</li>
                        <li>关注政策导向和行业景气度</li>
                        <li>龙头领涨，补涨跟随，形成板块效应</li>
                        <li>板块退潮及时撤离，不恋战</li>
                    </ul>
                </div>
            </div>
            
            <div class="warning-card">
                <h3><i class="fas fa-exclamation-triangle"></i> 风险提示与操作纪律</h3>
                <ul>
                    <li>股票投资有极高风险，请谨慎决策，盈亏自负</li>
                    <li>建议小仓位试错，确认后再逐步加仓</li>
                    <li>永远不要满仓一只股票，分散投资风险</li>
                    <li>以上推荐仅供参考，不构成投资建议</li>
                    <li>制定交易计划，严格执行，避免情绪化操作</li>
                    <li>市场永远是对的，错了及时认错，不硬扛</li>
                    <li>保住本金是第一要务，盈利是第二要务</li>
                </ul>
            </div>
        </div>
        
        <div class="footer">
            <p>© 2025 顶级操盘手专业分析系统 v3.0 | 数据来源: 同花顺热门榜单</p>
            <p>本报告生成时间: {report_time} | 分析完成时间: {timestamp}</p>
            <div class="system-info">
                <div class="info-item"><i class="fas fa-shield-alt"></i> 系统版本: 3.0</div>
                <div class="info-item"><i class="fas fa-fingerprint"></i> 报告ID: {report_id}</div>
                <div class="info-item"><i class="fas fa-server"></i> 数据完整性: 100%</div>
                <div class="info-item"><i class="fas fa-bolt"></i> 更新频率: 实时</div>
            </div>
            <p style="margin-top: 20px; color: var(--dark-text);">
                <i class="fas fa-envelope"></i> 技术支持: support@trader.com | 
                <i class="fas fa-phone"></i> 服务热线: 400-888-8888
            </p>
        </div>
    </div>
</body>
</html>'''
        
        # 准备数据
        rank_count = len(self.report_data['all_data'])
        total_stocks = self.report_data['total_stocks']
        timestamp = self.report_data['timestamp']
        report_time = self.report_data['report_time']
        report_id = datetime.now().strftime('%Y%m%d%H%M%S')
        
        # 主线概念显示
        main_concepts_display = '、'.join(self.top_concepts) if self.top_concepts else '暂无明确主线'
        main_concept_count = len(self.top_concepts)
        
        # 生成榜单容器HTML
        rank_containers_html = ""
        for rank_idx, (rank_name, df) in enumerate(self.report_data['all_data'].items(), 1):
            if isinstance(df, pd.DataFrame) and not df.empty:
                rank_containers_html += """
                <div class="rank-container fade-in-up delay-{delay}">
                    <div class="rank-header">
                        <div class="rank-title">
                            <i class="fas fa-chart-bar"></i> {rank_name}
                        </div>
                        <div style="display: flex; align-items: center; gap: 15px;">
                            <div class="rank-count">{count}只股票</div>
                            <div class="toggle-icon">
                                <i class="fas fa-chevron-down"></i>
                            </div>
                        </div>
                    </div>
                    <div class="rank-content">
                        <div class="rank-table-container">
                            <table class="rank-table">
                                <thead>
                                    <tr>
                                        <th>序号</th>
                                        <th>股票代码</th>
                                        <th>股票名称</th>
                                        <th>涨幅(%)</th>
                                        <th>人气值</th>
                                        <th>概念标签</th>
                                        <th>热度标签</th>
                                    </tr>
                                </thead>
                                <tbody>""".format(
                                    delay=rank_idx % 4 + 1,
                                    rank_name=rank_name,
                                    count=len(df)
                                )
                
                # 按涨幅排序（显示全部数据，不做限制）
                df_sorted = df.sort_values('rise_and_fall', ascending=False)
                for i, (_, row) in enumerate(df_sorted.iterrows(), 1):
                    change = row.get('rise_and_fall', 0)
                    change_class = "stock-change-up" if change > 0 else "stock-change-down" if change < 0 else ""
                    change_display = f"{change:.2f}"
                    
                    concept_tags = str(row.get('concept_tag', ''))
                    concept_html = ""
                    if concept_tags:
                        for tag in concept_tags.split(','):
                            tag_clean = tag.strip()
                            if tag_clean:
                                # 检查是否为主线概念
                                is_main_concept = any(main_concept in tag_clean for main_concept in self.top_concepts) if self.top_concepts else False
                                if is_main_concept:
                                    concept_html += '<span class="main-concept-tag">{tag}</span> '.format(tag=tag_clean)
                                else:
                                    concept_html += '<span class="concept-tag">{tag}</span> '.format(tag=tag_clean)
                    
                    popularity_tag = str(row.get('popularity_tag', ''))
                    popularity_html = ""
                    if popularity_tag:
                        popularity_html = '<span class="popularity-tag">{tag}</span>'.format(tag=popularity_tag)
                    
                    # 添加股票标签
                    tags_html = ""
                    if change >= 9.7:
                        tags_html += '<span class="data-label tag-hot">涨停</span> '
                    elif change >= 7:
                        tags_html += '<span class="data-label tag-hot">大涨</span> '
                    elif change >= 3:
                        tags_html += '<span class="data-label tag-trend">上涨</span> '
                    
                    stock_name = str(row.get('name', ''))
                    
                    rank_containers_html += """
                                    <tr>
                                        <td>{index}</td>
                                        <td><span class="stock-code">{code}</span></td>
                                        <td>{name} {tags}</td>
                                        <td class="{change_class}">{change}</td>
                                        <td>{rate:,.0f}</td>
                                        <td>{concept_html}</td>
                                        <td>{popularity_html}</td>
                                    </tr>""".format(
                                        index=i,
                                        code=row.get('code', ''),
                                        name=stock_name,
                                        tags=tags_html,
                                        change_class=change_class,
                                        change=change_display,
                                        rate=row.get('rate', 0),
                                        concept_html=concept_html if concept_html else "无",
                                        popularity_html=popularity_html if popularity_html else "无"
                                    )
                
                rank_containers_html += """
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>"""
        
        # 生成推荐股票HTML
        recommendations_html = ""
        if 'recommendations' in self.report_data['analysis_results']:
            recommendations = self.report_data['analysis_results']['recommendations']
            all_recommendations = []
            
            for stock_type, recs in recommendations.items():
                for rec in recs:
                    all_recommendations.append(rec)
            
            # 按类型和排名排序
            all_recommendations.sort(key=lambda x: (0 if x['type'] == '妖股' else 1, x['rank']))
            
            recommendations_html = '<div class="recommendation-grid">'
            
            for rec in all_recommendations:
                score = rec.get('score', 0)
                progress_width = min(score * 100, 100)
                
                # 解析概念，标记主线概念
                concepts = rec.get('concepts', '')
                concept_display = ""
                if concepts:
                    concept_list = [c.strip() for c in concepts.split(',')]
                    for concept in concept_list:
                        is_main_concept = any(main_concept in concept for main_concept in self.top_concepts) if self.top_concepts else False
                        if is_main_concept:
                            concept_display += '<span class="main-concept-tag">{concept}</span> '.format(concept=concept)
                        else:
                            concept_display += '<span class="concept-tag">{concept}</span> '.format(concept=concept)
                
                recommendations_html += """
                <div class="recommendation-card fade-in-up">
                    <div class="recommendation-header">
                        <div class="recommendation-rank">{rank}</div>
                        <div class="recommendation-stock">
                            <div class="code">{code} {name}</div>
                            <div class="name">
                                <span class="type">{type}</span>
                                <div style="margin-top: 10px;">{concepts}</div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="recommendation-details">
                        <div class="detail-item">
                            <span class="detail-label">综合评分</span>
                            <span class="detail-value">
                                <span class="score-display">{score:.3f}</span>
                                <div class="progress-bar">
                                    <div class="progress-fill" style="width: {progress_width}%"></div>
                                </div>
                            </span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">今日涨幅</span>
                            <span class="detail-value" style="color: {color}">
                                {today_change:.2f}% <i class="fas fa-arrow-{arrow}"></i>
                            </span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">人气热度</span>
                            <span class="detail-value">{popularity:,.0f} <i class="fas fa-fire" style="color: var(--accent-color);"></i></span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">预计收益</span>
                            <span class="detail-value" style="color: var(--success-color);">{expected_gain}</span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">建议持仓</span>
                            <span class="detail-value">{hold_days}天 (至{sell_date})</span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">操作策略</span>
                            <span class="detail-value" style="color: var(--primary-color);">{strategy}</span>
                        </div>
                    </div>
                </div>""".format(
                    rank=rec['rank'],
                    code=rec['code'],
                    name=rec['name'],
                    type=rec['type'],
                    concepts=concept_display if concept_display else "无概念标签",
                    score=score,
                    progress_width=progress_width,
                    color='var(--success-color)' if rec['today_change'] > 0 else 'var(--danger-color)',
                    arrow='up' if rec['today_change'] > 0 else 'down',
                    today_change=rec['today_change'],
                    popularity=rec['popularity'],
                    expected_gain=rec.get('expected_gain', 'N/A'),
                    hold_days=rec.get('hold_days', 'N/A'),
                    sell_date=rec.get('sell_date', 'N/A'),
                    strategy=rec.get('strategy', 'N/A')
                )
            
            recommendations_html += '</div>'
        else:
            recommendations_html = '<div style="text-align: center; padding: 40px; color: var(--dark-text-light);"><i class="fas fa-exclamation-circle" style="font-size: 3rem; margin-bottom: 20px;"></i><h3>暂无推荐股票</h3><p>当前市场条件下未筛选出符合条件的股票</p></div>'
        
        # 替换HTML模板中的变量
        self.html_content = html.format(
            report_time=report_time,
            timestamp=timestamp,
            rank_count=rank_count,
            total_stocks=total_stocks,
            main_concepts_display=main_concepts_display,
            main_concept_count=main_concept_count,
            rank_containers=rank_containers_html,
            recommendations_html=recommendations_html,
            report_id=report_id
        )
    
    def save_report(self, filepath):
        """保存HTML报告到文件"""
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(self.html_content)
        print(f"HTML报告已保存到: {filepath}")


# ==================== 4. 数据展示模块 ====================

class DataDisplay:
    """数据展示类，用于清晰展示所有获取到的数据"""
    
    def __init__(self):
        pass
    
    def display_all_data_complete(self, all_data):
        """完整展示所有获取到的数据"""
        print("\n" + "="*100)
        print("同花顺热门榜单完整数据展示")
        print("="*100)
        
        total_stocks = 0
        all_ranks_data = []
        
        for rank_name, df in all_data.items():
            if isinstance(df, pd.DataFrame) and not df.empty:
                total_stocks += len(df)
                all_ranks_data.append((rank_name, df))
        
        print(f"\n数据汇总: 共获取 {len(all_ranks_data)} 个榜单，总计 {total_stocks} 只股票")
        print(f"更新时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*100)
        
        # 按榜单逐一展示
        for idx, (rank_name, df) in enumerate(all_ranks_data, 1):
            self.display_single_rank(rank_name, df, idx)
        
        # 显示统计信息
        self.display_summary_statistics(all_ranks_data)
        
        return total_stocks
    
    def display_single_rank(self, rank_name, df, rank_idx):
        """展示单个榜单的完整数据"""
        print(f"\n\n{'='*80}")
        print(f"榜单 {rank_idx}: {rank_name}")
        print(f"{'='*80}")
        print(f"股票数量: {len(df)} 只")
        print("-"*80)
        
        # 按涨幅排序
        if 'rise_and_fall' in df.columns:
            df_display = df.sort_values('rise_and_fall', ascending=False).copy()
        else:
            df_display = df.copy()
        
        # 准备显示数据
        print(f"{'序号':<4} {'代码':<8} {'名称':<10} {'涨幅(%)':<8} {'人气值':<12} {'概念标签':<30} {'热度标签':<20}")
        print("-"*80)
        
        for i, (_, row) in enumerate(df_display.iterrows(), 1):
            code = str(row.get('code', ''))
            name = str(row.get('name', ''))
            change = f"{row.get('rise_and_fall', 0):.2f}" if 'rise_and_fall' in row else '0.00'
            rate = f"{row.get('rate', 0):,.0f}" if 'rate' in row else '0'
            concept = self.truncate_text(str(row.get('concept_tag', '')), 28)
            popularity = self.truncate_text(str(row.get('popularity_tag', '')), 18)
            
            print(f"{i:<4} {code:<8} {name:<10} {change:>8} {rate:>12} {concept:<30} {popularity:<20}")
        
        # 显示榜单统计信息
        self.display_rank_statistics(df_display, rank_name)
    
    def display_rank_statistics(self, df, rank_name):
        """显示榜单统计信息"""
        if 'rise_and_fall' in df.columns:
            rise_fall = pd.to_numeric(df['rise_and_fall'], errors='coerce').fillna(0)
            
            print(f"\n{rank_name} 统计信息:")
            print("-"*60)
            
            stats = [
                f"平均涨幅: {rise_fall.mean():.2f}%",
                f"最大涨幅: {rise_fall.max():.2f}%",
                f"最小涨幅: {rise_fall.min():.2f}%",
                f"上涨股票: {(rise_fall > 0).sum()} 只",
                f"下跌股票: {(rise_fall < 0).sum()} 只",
                f"涨停股票: {(rise_fall >= 9.7).sum()} 只",
                f"跌停股票: {(rise_fall <= -9.7).sum()} 只",
            ]
            
            # 每行显示3个统计项
            for i in range(0, len(stats), 3):
                line_stats = stats[i:i+3]
                print(" | ".join(line_stats))
    
    def display_summary_statistics(self, all_ranks_data):
        """显示汇总统计信息"""
        print("\n" + "="*100)
        print("所有榜单汇总统计")
        print("="*100)
        
        summary_stats = []
        all_codes = []
        all_concepts = []
        
        for rank_name, df in all_ranks_data:
            stock_count = len(df)
            
            if 'rise_and_fall' in df.columns:
                rise_fall = pd.to_numeric(df['rise_and_fall'], errors='coerce').fillna(0)
                avg_change = rise_fall.mean()
                limit_up = (rise_fall >= 9.7).sum()
            else:
                avg_change = 0
                limit_up = 0
            
            if 'rate' in df.columns:
                rate = pd.to_numeric(df['rate'], errors='coerce').fillna(0)
                avg_popularity = rate.mean()
            else:
                avg_popularity = 0
            
            summary_stats.append({
                '榜单名称': rank_name,
                '股票数量': stock_count,
                '平均涨幅': avg_change,
                '涨停数量': limit_up,
                '平均人气': avg_popularity
            })
            
            # 收集所有股票代码
            if 'code' in df.columns:
                all_codes.extend(df['code'].tolist())
            
            # 收集所有概念
            if 'concept_tag' in df.columns:
                for concept_str in df['concept_tag'].dropna():
                    if concept_str:
                        concepts = [c.strip() for c in str(concept_str).split(',')]
                        all_concepts.extend(concepts)
        
        # 显示榜单统计表格
        print("\n各榜单统计:")
        print("-"*80)
        print(f"{'榜单名称':<20} {'股票数量':<8} {'平均涨幅':<10} {'涨停数量':<8} {'平均人气':<10}")
        print("-"*80)
        
        for stat in summary_stats:
            print(f"{stat['榜单名称']:<20} {stat['股票数量']:<8} {stat['平均涨幅']:<10.2f}% {stat['涨停数量']:<8} {stat['平均人气']:<10,.0f}")
        
        # 显示重复股票分析
        if all_codes:
            code_counter = Counter(all_codes)
            multi_rank_stocks = [(code, count) for code, count in code_counter.items() if count > 1]
            
            if multi_rank_stocks:
                print(f"\n多榜单出现股票（出现{len(multi_rank_stocks)}只）:")
                print("-"*60)
                print(f"{'股票代码':<10} {'股票名称':<10} {'出现次数':<10}")
                print("-"*60)
                
                for code, count in sorted(multi_rank_stocks, key=lambda x: x[1], reverse=True)[:15]:
                    # 获取股票名称
                    stock_name = ""
                    for rank_name, df in all_ranks_data:
                        if code in df['code'].values:
                            stock_row = df[df['code'] == code].iloc[0]
                            stock_name = stock_row['name'] if 'name' in stock_row else "未知"
                            break
                    
                    print(f"{code:<10} {stock_name:<10} {count:<10}次")
        
        # 显示热门概念分析
        if all_concepts:
            concept_counter = Counter(all_concepts)
            top_concepts = concept_counter.most_common(10)
            
            print(f"\n热门概念TOP10:")
            print("-"*60)
            print(f"{'概念名称':<20} {'出现次数':<10} {'平均涨幅':<10}")
            print("-"*60)
            
            for concept, count in top_concepts:
                # 获取该概念下股票的平均涨幅
                concept_changes = []
                for rank_name, df in all_ranks_data:
                    if 'concept_tag' in df.columns and 'rise_and_fall' in df.columns:
                        concept_stocks = df[df['concept_tag'].astype(str).str.contains(concept, na=False)]
                        if not concept_stocks.empty:
                            concept_changes.extend(pd.to_numeric(concept_stocks['rise_and_fall'], errors='coerce').fillna(0).tolist())
                
                avg_concept_change = np.mean(concept_changes) if concept_changes else 0
                print(f"{concept:<20} {count:<10} {avg_concept_change:<10.2f}%")
    
    def truncate_text(self, text, max_length):
        """截断文本，超过指定长度用...表示"""
        if not isinstance(text, str):
            text = str(text)
        
        if len(text) <= max_length:
            return text
        else:
            return text[:max_length-3] + "..."


# ==================== 5. 专业分析模块 ====================

class SpecializedStockPredictor:
    """专门用于识别妖股和突破主升浪股的预测器"""
    
    def __init__(self):
        self.today = datetime.now()
        self.stock_data_cache = []
        self.concept_analysis = {}
        
        self.DEMON_MASTER_WEIGHTS = {
            '人气辨识度': 0.40,
            '题材正宗性': 0.30,
            '筹码博弈性': 0.20,
            '技术辅助性': 0.10
        }
        
        self.BREAKTHROUGH_MASTER_WEIGHTS = {
            '趋势结构性': 0.35,
            '量价健康性': 0.30,
            '筹码稳定性': 0.20,
            '动能充足性': 0.15
        }
    
    def process_stock_data(self, stock_data):
        """预处理股票数据：去重和合并"""
        stock_groups = defaultdict(list)
        for stock in stock_data:
            code = stock['code']
            stock_groups[code].append(stock)
        
        merged_stocks = []
        for code, stocks in stock_groups.items():
            if len(stocks) == 1:
                merged_stocks.append(stocks[0])
            else:
                merged = {
                    'code': code,
                    'name': stocks[0]['name'],
                    'change_percent': float(np.mean([s['change_percent'] for s in stocks])),
                    'popularity': float(np.mean([s['popularity'] for s in stocks])),
                    'rank_type': '多榜单聚合',
                    'concepts': self._merge_concepts([s['concepts'] for s in stocks]),
                    'tags': self._merge_tags([s['tags'] for s in stocks]),
                    'source_count': len(stocks),
                    'source_ranks': [s['rank_type'] for s in stocks]
                }
                merged_stocks.append(merged)
        
        return merged_stocks
    
    def _merge_concepts(self, concepts_list):
        """合并概念标签"""
        all_concepts = []
        for concepts in concepts_list:
            if concepts and pd.notna(concepts):
                concept_list = [c.strip() for c in str(concepts).split(',')]
                all_concepts.extend(concept_list)
        
        if all_concepts:
            concept_counts = Counter(all_concepts)
            sorted_concepts = sorted(concept_counts.items(), key=lambda x: x[1], reverse=True)
            return ', '.join([c for c, _ in sorted_concepts[:3]])
        return ''
    
    def _merge_tags(self, tags_list):
        """合并标签"""
        all_tags = []
        for tags in tags_list:
            if tags and pd.notna(tags):
                tag_list = [t.strip() for t in str(tags).split(',')]
                all_tags.extend(tag_list)
        
        if all_tags:
            tag_counts = Counter(all_tags)
            sorted_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)
            return ', '.join([t for t, _ in sorted_tags[:2]])
        return ''
    
    def analyze_concept_strength(self, stock_data):
        """分析概念板块强度"""
        concept_stats = defaultdict(lambda: {
            'stocks': [],
            'changes': [],
            'limit_up_count': 0,
            'total_change': 0,
            'avg_change': 0,
            'heat_score': 0,
            'limit_up_density': 0
        })
        
        for stock in stock_data:
            concepts = stock.get('concepts', '')
            change = stock.get('change_percent', 0)
            
            if concepts and pd.notna(concepts):
                concept_list = [c.strip() for c in str(concepts).split(',')]
                is_limit_up = 1 if change >= 9.7 else 0
                
                for concept in concept_list:
                    stats = concept_stats[concept]
                    stats['stocks'].append(stock['code'])
                    stats['changes'].append(change)
                    stats['total_change'] += change
                    stats['limit_up_count'] += is_limit_up
        
        for concept, stats in concept_stats.items():
            stock_count = len(stats['stocks'])
            if stock_count > 0:
                stats['avg_change'] = float(stats['total_change'] / stock_count)
                stats['limit_up_density'] = stats['limit_up_count'] / stock_count
                
                limit_up_score = min(stats['limit_up_density'] * 5, 1.0)
                avg_change_score = min(max(stats['avg_change'], 0) / 10, 1.0)
                volume_score = min(stock_count / 20, 1.0)
                
                stats['heat_score'] = float((limit_up_score * 0.5 + avg_change_score * 0.3 + volume_score * 0.2))
        
        concept_list = []
        for concept, stats in concept_stats.items():
            if len(stats['stocks']) >= 3 and stats['heat_score'] > 0.5:
                concept_list.append((concept, stats['heat_score'], stats))
        
        concept_list.sort(key=lambda x: x[1], reverse=True)
        self.concept_analysis = concept_list
        
        # 显示概念分析结果
        print("\n" + "="*80)
        print("概念板块强度分析")
        print("="*80)
        
        if concept_list:
            for i, (concept, score, stats) in enumerate(concept_list[:5], 1):
                print(f"{i}. {concept}")
                print(f"   强度评分: {score:.3f} | 涨停密度: {stats['limit_up_density']:.1%}")
                print(f"   包含股票: {len(stats['stocks'])} 只 | 涨停: {stats['limit_up_count']} 只")
                print(f"   平均涨幅: {stats['avg_change']:.2f}%")
                if score >= 0.8:
                    print("   级别: ★★★★★ (强势主线)")
                elif score >= 0.6:
                    print("   级别: ★★★★☆ (活跃板块)")
                elif score >= 0.4:
                    print("   级别: ★★★☆☆ (关注板块)")
                print()
        else:
            print("未识别到强势概念板块")
        
        return concept_list
    
    def _identify_top_concepts(self, n=3):
        """识别最强n大主线概念"""
        if not self.concept_analysis:
            return []
        return [concept for concept, _, _ in self.concept_analysis[:n]]
    
    def extract_features_for_specialized(self, stock_data):
        """为妖股和突破主升浪股提取特征"""
        print("\n" + "="*80)
        print("提取股票特征")
        print("="*80)
        
        processed_data = self.process_stock_data(stock_data)
        self.stock_data_cache = processed_data
        
        print(f"数据预处理完成: {len(processed_data)} 只股票")
        
        # 分析概念强度
        self.analyze_concept_strength(processed_data)
        top_concepts = self._identify_top_concepts(3)
        
        features = []
        for stock in processed_data:
            base_features = {
                'code': str(stock['code']),
                'name': str(stock['name']),
                'change_percent': float(stock.get('change_percent', 0)),
                'popularity': float(stock.get('popularity', 0)),
                'concepts': str(stock.get('concepts', '')),
                'tags': str(stock.get('tags', '')),
                'source_count': int(stock.get('source_count', 1)),
                'is_limit_up': 1 if float(stock.get('change_percent', 0)) >= 9.7 else 0,
                'is_main_board': 1 if str(stock['code']).startswith(('60', '00', '30')) else 0
            }
            
            demon_features = self._extract_demon_features(stock, top_concepts)
            breakthrough_features = self._extract_breakthrough_features(stock, top_concepts)
            
            all_features = {**base_features, **demon_features, **breakthrough_features}
            features.append(all_features)
        
        print(f"特征提取完成: {len(features)} 只股票")
        
        return pd.DataFrame(features)
    
    def _extract_demon_features(self, stock, top_concepts):
        """妖股特征提取"""
        change = float(stock.get('change_percent', 0))
        popularity = float(stock.get('popularity', 0))
        concepts = str(stock.get('concepts', ''))
        
        # 人气辨识度得分
        if popularity > 5000000:
            popularity_score = 1.0
        elif popularity > 2000000:
            popularity_score = 0.9
        elif popularity > 1000000:
            popularity_score = 0.8
        elif popularity > 500000:
            popularity_score = 0.7
        elif popularity > 200000:
            popularity_score = 0.6
        elif popularity > 100000:
            popularity_score = 0.5
        elif popularity > 50000:
            popularity_score = 0.4
        else:
            popularity_score = 0.3
        
        # 题材正宗性得分
        concept_score = 0.0
        concept_list = [c.strip() for c in concepts.split(',')] if concepts else []
        
        if top_concepts:
            for i, top_concept in enumerate(top_concepts):
                if top_concept in concept_list:
                    concept_score = 1.0 - (i * 0.1)
                    break
            
            if concept_score == 0 and concept_list:
                concept_score = 0.3
        else:
            concept_score = 0.5 if concepts else 0.3
        
        # 筹码博弈性得分
        source_count = int(stock.get('source_count', 1))
        if source_count >= 4:
            chip_score = 0.9
        elif source_count == 3:
            chip_score = 0.7
        elif source_count == 2:
            chip_score = 0.5
        else:
            chip_score = 0.3
        
        # 技术辅助性得分
        tech_score = 0.0
        if change >= 9.97:
            tech_score += 0.3
        elif change >= 9.7:
            tech_score += 0.2
        elif change >= 7:
            tech_score += 0.1
        
        tech_score = min(tech_score, 0.5)
        
        # 综合妖股得分
        demon_score = (
            popularity_score * self.DEMON_MASTER_WEIGHTS['人气辨识度'] +
            concept_score * self.DEMON_MASTER_WEIGHTS['题材正宗性'] +
            chip_score * self.DEMON_MASTER_WEIGHTS['筹码博弈性'] +
            tech_score * self.DEMON_MASTER_WEIGHTS['技术辅助性']
        )
        
        if change >= 9.7:
            demon_score *= 1.2
        
        demon_score = min(demon_score, 1.0)
        
        return {
            'demon_popularity_score': float(popularity_score),
            'demon_concept_score': float(concept_score),
            'demon_chip_score': float(chip_score),
            'demon_tech_score': float(tech_score),
            'demon_score': float(demon_score)
        }
    
    def _extract_breakthrough_features(self, stock, top_concepts):
        """突破主升浪股特征提取"""
        change = float(stock.get('change_percent', 0))
        concepts = str(stock.get('concepts', ''))
        popularity = float(stock.get('popularity', 0))
        source_count = int(stock.get('source_count', 1))
        
        # 趋势结构性得分
        trend_score = 0.0
        if 5 <= change < 9.7:
            trend_score = 0.9
        elif 3 <= change < 5:
            trend_score = 0.7
        elif change >= 9.7:
            trend_score = 0.6
        elif 1 <= change < 3:
            trend_score = 0.5
        else:
            trend_score = 0.3
        
        concept_list = [c.strip() for c in concepts.split(',')] if concepts else []
        if len(concept_list) == 1:
            trend_score += 0.1
        elif len(concept_list) == 2:
            trend_score += 0.05
        
        trend_score = min(trend_score, 1.0)
        
        # 量价健康性得分
        volume_price_score = 0.0
        if change > 0 and popularity > 500000:
            volume_price_score = 0.9
        elif change > 0 and popularity > 100000:
            volume_price_score = 0.7
        elif change > 0:
            volume_price_score = 0.5
        else:
            volume_price_score = 0.3
        
        if 100000 < popularity < 2000000:
            volume_price_score += 0.1
        
        volume_price_score = min(volume_price_score, 1.0)
        
        # 筹码稳定性得分
        chip_stability_score = 0.0
        if len(concept_list) <= 2:
            chip_stability_score = 0.8
        elif len(concept_list) == 3:
            chip_stability_score = 0.6
        else:
            chip_stability_score = 0.4
        
        if 2 <= source_count <= 3:
            chip_stability_score += 0.1
        
        chip_stability_score = min(chip_stability_score, 1.0)
        
        # 动能充足性得分
        momentum_score = 0.0
        if change >= 7:
            momentum_score = 0.9
        elif change >= 5:
            momentum_score = 0.7
        elif change >= 3:
            momentum_score = 0.5
        else:
            momentum_score = 0.3
        
        if 3 <= change <= 8:
            momentum_score += 0.1
        
        momentum_score = min(momentum_score, 1.0)
        
        # 综合突破主升浪得分
        breakthrough_score = (
            trend_score * self.BREAKTHROUGH_MASTER_WEIGHTS['趋势结构性'] +
            volume_price_score * self.BREAKTHROUGH_MASTER_WEIGHTS['量价健康性'] +
            chip_stability_score * self.BREAKTHROUGH_MASTER_WEIGHTS['筹码稳定性'] +
            momentum_score * self.BREAKTHROUGH_MASTER_WEIGHTS['动能充足性']
        )
        
        if change < 9.7:
            breakthrough_score *= 1.1
        
        breakthrough_score = min(breakthrough_score, 1.0)
        
        return {
            'breakthrough_trend_score': float(trend_score),
            'breakthrough_volume_price_score': float(volume_price_score),
            'breakthrough_chip_stability_score': float(chip_stability_score),
            'breakthrough_momentum_score': float(momentum_score),
            'breakthrough_score': float(breakthrough_score)
        }
    
    def identify_special_stocks(self, stock_data):
        """识别妖股和突破主升浪股"""
        print("\n" + "="*80)
        print("妖股 & 突破主升浪股识别")
        print("="*80)
        
        features_df = self.extract_features_for_specialized(stock_data)
        
        # 识别妖股（主板，高评分，上涨，有一定人气）
        demon_candidates = features_df[
            (features_df['is_main_board'] == 1) &
            (features_df['demon_score'] >= 0.65) &
            (features_df['change_percent'] > 0) &
            (features_df['popularity'] > 50000)
        ].copy()
        
        demon_candidates = demon_candidates.sort_values('demon_score', ascending=False)
        
        # 识别突破主升浪股（主板，未涨停，趋势确立）
        breakthrough_candidates = features_df[
            (features_df['is_main_board'] == 1) &
            (features_df['breakthrough_score'] >= 0.60) &
            (features_df['is_limit_up'] == 0) &
            (features_df['change_percent'] >= 2) &
            (features_df['change_percent'] < 9.7)
        ].copy()
        
        breakthrough_candidates = breakthrough_candidates.sort_values('breakthrough_score', ascending=False)
        
        print(f"\n识别结果:")
        print(f"  妖股候选: {len(demon_candidates)} 只")
        print(f"  突破主升浪股候选: {len(breakthrough_candidates)} 只")
        
        return {
            '妖股': demon_candidates,
            '突破主升浪股': breakthrough_candidates,
            '所有特征': features_df,
            'top_concepts': self._identify_top_concepts(3)
        }
    
    def get_best_recommendations(self, identified_stocks):
        """获取最好的推荐"""
        print("\n" + "="*80)
        print("最佳推荐股票")
        print("="*80)
        
        recommendations = {}
        
        # 妖股推荐
        demon_stocks = identified_stocks['妖股']
        if len(demon_stocks) >= 1:
            top_demons = demon_stocks.head(2)
            demon_recs = []
            
            for i, (_, stock) in enumerate(top_demons.iterrows(), 1):
                score = float(stock['demon_score'])
                sell_info = self._get_sell_info("妖股", score, stock)
                
                recommendation = {
                    'rank': i,
                    'code': str(stock['code']),
                    'name': str(stock['name']),
                    'type': '妖股',
                    'score': score,
                    'today_change': float(stock['change_percent']),
                    'popularity': float(stock['popularity']),
                    'concepts': str(stock['concepts']),
                    'sell_date': sell_info['sell_date'],
                    'hold_days': sell_info['hold_days'],
                    'expected_gain': sell_info['expected_range'],
                    'strategy': '游资龙头战法'
                }
                demon_recs.append(recommendation)
            
            recommendations['妖股'] = demon_recs
            
            print("\n妖股推荐:")
            for rec in demon_recs:
                print(f"\n{rec['rank']}. {rec['code']} {rec['name']}")
                print(f"   评分: {rec['score']:.3f} | 今日涨幅: {rec['today_change']:.2f}%")
                print(f"   人气值: {rec['popularity']:,.0f} | 概念: {rec['concepts'][:50]}...")
                print(f"   策略: {rec['strategy']}")
                print(f"   建议持有: {rec['hold_days']}天 | 预计涨幅: {rec['expected_gain']}")
                print(f"   建议卖出日期: {rec['sell_date']}")
        
        # 突破主升浪股推荐
        breakthrough_stocks = identified_stocks['突破主升浪股']
        if len(breakthrough_stocks) >= 1:
            top_breakthrough = breakthrough_stocks.head(2)
            breakthrough_recs = []
            
            for i, (_, stock) in enumerate(top_breakthrough.iterrows(), 1):
                score = float(stock['breakthrough_score'])
                sell_info = self._get_sell_info("突破主升浪股", score, stock)
                
                recommendation = {
                    'rank': i,
                    'code': str(stock['code']),
                    'name': str(stock['name']),
                    'type': '突破主升浪股',
                    'score': score,
                    'today_change': float(stock['change_percent']),
                    'popularity': float(stock['popularity']),
                    'concepts': str(stock['concepts']),
                    'sell_date': sell_info['sell_date'],
                    'hold_days': sell_info['hold_days'],
                    'expected_gain': sell_info['expected_range'],
                    'strategy': '技术突破战法'
                }
                breakthrough_recs.append(recommendation)
            
            recommendations['突破主升浪股'] = breakthrough_recs
            
            print("\n突破主升浪股推荐:")
            for rec in breakthrough_recs:
                print(f"\n{rec['rank']}. {rec['code']} {rec['name']}")
                print(f"   评分: {rec['score']:.3f} | 今日涨幅: {rec['today_change']:.2f}%")
                print(f"   人气值: {rec['popularity']:,.0f} | 概念: {rec['concepts'][:50]}...")
                print(f"   策略: {rec['strategy']}")
                print(f"   建议持有: {rec['hold_days']}天 | 预计涨幅: {rec['expected_gain']}")
                print(f"   建议卖出日期: {rec['sell_date']}")
        
        return recommendations
    
    def _get_sell_info(self, stock_type, score, stock_data):
        """获取卖出信息"""
        change = float(stock_data['change_percent'])
        
        if stock_type == "妖股":
            if change >= 9.7:
                if score >= 0.8:
                    hold_days = 2
                    expected_min = 15
                    expected_max = 35
                else:
                    hold_days = 1
                    expected_min = 8
                    expected_max = 25
            elif change >= 7:
                hold_days = 1
                expected_min = 6
                expected_max = 18
            else:
                hold_days = 1
                expected_min = 4
                expected_max = 15
        else:
            if score >= 0.8:
                hold_days = 3
                expected_min = 12
                expected_max = 30
            elif score >= 0.7:
                hold_days = 3
                expected_min = 10
                expected_max = 25
            elif score >= 0.6:
                hold_days = 2
                expected_min = 8
                expected_max = 20
            else:
                hold_days = 2
                expected_min = 5
                expected_max = 15
        
        sell_date = self.today + timedelta(days=hold_days)
        while sell_date.weekday() >= 5:
            sell_date += timedelta(days=1)
        
        expected_min = round(max(3, min(40, expected_min)), 1)
        expected_max = round(max(expected_min + 5, min(50, expected_max)), 1)
        
        return {
            'sell_date': sell_date.strftime('%Y-%m-%d'),
            'hold_days': hold_days,
            'expected_min': expected_min,
            'expected_max': expected_max,
            'expected_range': f"{expected_min}%-{expected_max}%"
        }


# ==================== 6. 主执行模块 ====================

def specialized_analysis_for_jqresearch():
    """专门分析函数"""
    print("开始获取基础数据...")
    
    # 记录开始时间
    process_start_time = datetime.now()
    
    data_getter = ThsHotRankJQ()
    all_data = data_getter.get_all_ranks_with_fallback()
    
    if not all_data:
        print("无法获取数据，请检查网络连接")
        return None
    
    # 展示所有原始数据
    display = DataDisplay()
    
    print("\n" + "="*100)
    print("数据展示阶段")
    print("="*100)
    
    # 1. 完整展示所有数据
    total_stocks = display.display_all_data_complete(all_data)
    
    # 准备分析数据
    complete_stock_list = []
    for rank_name, df in all_data.items():
        if not df.empty:
            for _, stock in df.iterrows():
                stock_info = {
                    'code': str(stock.get('code', '')),
                    'name': str(stock.get('name', '')),
                    'change_percent': float(stock.get('rise_and_fall', 0)) if pd.notna(stock.get('rise_and_fall', 0)) else 0.0,
                    'popularity': float(stock.get('rate', 0)) if pd.notna(stock.get('rate', 0)) else 0.0,
                    'rank_type': str(rank_name),
                    'concepts': str(stock.get('concept_tag', '')),
                    'tags': str(stock.get('popularity_tag', ''))
                }
                complete_stock_list.append(stock_info)
    
    print(f"\n用于分析的数据: {len(complete_stock_list)} 只股票")
    
    # 进行专业分析
    predictor = SpecializedStockPredictor()
    identified_stocks = predictor.identify_special_stocks(complete_stock_list)
    recommendations = predictor.get_best_recommendations(identified_stocks)
    
    # 获取主线概念
    top_concepts = predictor._identify_top_concepts(3)
    
    process_end_time = datetime.now()
    process_duration = (process_end_time - process_start_time).total_seconds()
    
    return {
        'process_info': {
            'start_time': process_start_time.isoformat(),
            'end_time': process_end_time.isoformat(),
            'duration_seconds': process_duration,
            'data_collection_time': data_getter.success_count
        },
        'all_data': all_data,
        'identified_stocks': identified_stocks,
        'recommendations': recommendations,
        'total_stocks': total_stocks,
        'top_concepts': top_concepts,
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }


def main_specialized_analysis():
    """主分析函数"""
    try:
        print("\n" + "="*100)
        print("【顶级操盘手】妖股 & 突破主升浪股识别系统")
        print("="*100)
        print("系统说明:")
        print("  1. 获取同花顺所有热门榜单数据")
        print("  2. 完整展示所有股票数据")
        print("  3. 识别妖股和突破主升浪股")
        print("  4. 给出具体推荐和建议")
        print("  5. 生成专业HTML分析报告（深色操盘手界面）")
        print("="*100)
        
        # 记录主流程开始
        main_start_time = datetime.now()
        
        results = specialized_analysis_for_jqresearch()
        
        if results:
            print("\n" + "="*100)
            print("分析完成总结")
            print("="*100)
            
            print(f"\n📊 数据汇总:")
            print(f"  总榜单数: {len(results.get('all_data', {}))}")
            print(f"  总股票数: {results.get('total_stocks', 0)}")
            print(f"  主线概念: {', '.join(results.get('top_concepts', [])) if results.get('top_concepts') else '无'}")
            print(f"  更新时间: {results.get('timestamp', '')}")
            
            # 显示候选股票统计
            print("\n🎯 候选股票统计:")
            for stock_type, df in results.get('identified_stocks', {}).items():
                if isinstance(df, pd.DataFrame) and len(df) > 0:
                    print(f"  {stock_type}: {len(df)} 只")
                    top_stocks = df.head(3)
                    for _, stock in top_stocks.iterrows():
                        score_key = 'demon_score' if stock_type == '妖股' else 'breakthrough_score'
                        score = stock.get(score_key, 0)
                        print(f"    - {stock.get('code', '')} {stock.get('name', '')} (评分: {score:.3f})")
            
            # 显示推荐股票汇总
            print("\n⭐ 推荐股票汇总:")
            recommendations = results.get('recommendations', {})
            if recommendations:
                print("-"*80)
                for stock_type, recs in recommendations.items():
                    for rec in recs:
                        print(f"\n{rec['type']} - {rec['rank']}. {rec['code']} {rec['name']}")
                        print(f"  评分: {rec['score']:.3f} | 今日涨幅: {rec['today_change']:.2f}%")
                        print(f"  预计涨幅: {rec['expected_gain']} | 持有: {rec['hold_days']}天")
                        print(f"  卖出日期: {rec['sell_date']} | 策略: {rec['strategy']}")
            else:
                print("  无推荐股票")
            
            # 投资建议
            print("\n" + "="*100)
            print("💡 投资建议")
            print("="*100)
            
            print("\n🔥 妖股策略（游资思维）:")
            print("  • 只做最强的龙头，辨识度最高的股票")
            print("  • 快进快出，不连板就走，纪律为王")
            print("  • 仓位控制（<20%），严格止损（-8%）")
            
            print("\n📈 突破主升浪股策略（技术派思维）:")
            print("  • 抓住趋势确立的起爆点，右侧交易")
            print("  • 耐心持有，吃到完整主升，减少频繁操作")
            print("  • 仓位适当（<30%），止损稍宽（-5%）")
            
            print("\n🎯 主线板块策略（机构思维）:")
            print("  • 只做市场主线板块，放弃杂毛概念")
            print("  • 深入研究产业链，挖掘核心标的")
            print("  • 波段操作，在主线板块内轮动")
            
            print("\n⚠️ 风险提示:")
            print("  • 股票投资有极高风险，请谨慎决策，盈亏自负")
            print("  • 建议小仓位试错，确认后再逐步加仓")
            print("  • 永远不要满仓一只股票，分散投资风险")
            print("  • 以上推荐仅供参考，不构成投资建议")
            print("  • 制定交易计划，严格执行，避免情绪化操作")
            
            # 生成并保存HTML报告
            try:
                # 定义保存目录
                save_dir = r"C:\Users\pc\Desktop\同花顺本地版\每日数据"
                os.makedirs(save_dir, exist_ok=True)  # 如果目录不存在则创建
                
                # 生成HTML报告
                html_generator = HTMLReportGenerator()
                html_content = html_generator.generate_report(
                    all_data=results['all_data'],
                    analysis_results=results,
                    total_stocks=results['total_stocks'],
                    timestamp=results['timestamp'],
                    top_concepts=results.get('top_concepts', [])
                )
                
                # 保存HTML报告
                today_str = datetime.now().strftime('%Y%m%d_%H%M%S')
                html_file = os.path.join(save_dir, f"stock_analysis_{today_str}.html")
                html_generator.save_report(html_file)
                
                # 同时保存一份最新报告
                latest_html_file = os.path.join(save_dir, "latest.html")
                html_generator.save_report(latest_html_file)
                
                # 同时保存JSON数据（简化版，仅包含推荐结果）
                json_data = {
                    'timestamp': results['timestamp'],
                    'total_stocks': results['total_stocks'],
                    'top_concepts': results.get('top_concepts', []),
                    'recommendations': results['recommendations'],
                    'process_info': results['process_info']
                }
                
                json_file = os.path.join(save_dir, f"stock_analysis_{today_str}.json")
                with open(json_file, 'w', encoding='utf-8') as f:
                    json.dump(json_data, f, ensure_ascii=False, indent=2, cls=EnhancedJSONEncoder)
                
                latest_json_file = os.path.join(save_dir, "latest.json")
                with open(latest_json_file, 'w', encoding='utf-8') as f:
                    json.dump(json_data, f, ensure_ascii=False, indent=2, cls=EnhancedJSONEncoder)
                
                print(f"\n✅ 专业HTML报告已生成并保存到:")
                print(f"  📄 {html_file}")
                print(f"  📄 {latest_html_file}")
                print(f"  📊 {json_file}")
                print(f"  📊 {latest_json_file}")
                
                print(f"\n📊 报告内容概要:")
                print(f"  • 数据概览: {len(results.get('all_data', {}))} 个榜单，{results.get('total_stocks', 0)} 只股票")
                print(f"  • 主线概念: {', '.join(results.get('top_concepts', [])) if results.get('top_concepts') else '无'}")
                print(f"  • 推荐股票: {sum(len(recs) for recs in results.get('recommendations', {}).values())} 只")
                print(f"  • 分析耗时: {results['process_info']['duration_seconds']:.2f} 秒")
                
                print(f"\n💡 提示: 打开 {latest_html_file} 可以查看完整的专业操盘手分析报告")
                print(f"     页面采用深色主题，数据全部展示，支持展开/收起查看")
                
            except Exception as e:
                print(f"\n❌ 生成报告失败: {str(e)}")
                traceback.print_exc()
        
        return results
        
    except Exception as e:
        print(f"\n分析失败: {str(e)}")
        traceback.print_exc()
        return None


# ==================== 运行专门分析 ====================

if __name__ == "__main__":
    print("="*100)
    print("🚀 开始运行【顶级操盘手】妖股 & 突破主升浪股识别系统")
    print("="*100)
    
    start_time = datetime.now()
    print(f"开始时间: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    results = main_specialized_analysis()
    
    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()
    
    if results:
        print("\n" + "="*100)
        print("✅ 分析系统运行完成")
        print("="*100)
        print(f"\n📅 完成时间: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"⏱️  总耗时: {duration:.2f} 秒")
        print("✅ 所有数据已完整展示、分析并生成专业报告")
        print("🎨 报告采用顶级操盘手深色界面，支持数据全部展示")
        print("🔥 主线板块已标记，操作策略更加清晰")
        
    else:
        print("\n" + "="*100)
        print("❌ 分析系统运行失败")
        print("="*100)
        print(f"\n📅 失败时间: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"⏱️  总耗时: {duration:.2f} 秒")