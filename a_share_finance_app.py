#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A股30年核心财务指标本地看板。

启动：python a_share_finance_app.py
访问：本机 http://127.0.0.1:8765；局域网 http://<本机局域网IP>:8765
数据：同花顺F10公开页面；缓存：同目录下 a_share_finance.db（SQLite）。
"""
from __future__ import annotations

import argparse
import bisect
import csv
import html
import json
import math
import re
import sqlite3
import statistics
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO, StringIO
from pathlib import Path

HOST = "0.0.0.0"
DEFAULT_PORT = 8765
APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "a_share_finance.db"
DB_LOCK = threading.Lock()
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/140 Safari/537.36"
THS_PAGE = "https://basic.10jqka.com.cn/{code}/finance.html"
THS_API = "https://basic.10jqka.com.cn/api/stock/finance/{code}_{kind}.json"
SEARCH_API = "https://searchapi.eastmoney.com/api/suggest/get?input={query}&type=14&token=D43BF722C8E33BDC906FB84D85E326E8"
TOTAL_RETURN_API = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={symbol},month,1990-01-01,2099-12-31,1000,hfq"
HISTORICAL_PRICE_API = "https://web.ifzq.gtimg.cn/appstock/app/kline/kline?param={symbol},month,1990-01-01,2099-12-31,1000"
UNADJUSTED_PRICE_API = "https://web.ifzq.gtimg.cn/appstock/app/kline/kline?param={symbol},month,1990-01-01,2099-12-31,1000"
LATEST_QUOTE_API = "https://d.10jqka.com.cn/v6/line/hs_{code}/01/today.js"
REALTIME_VALUATION_API = "https://d.10jqka.com.cn/v2/realhead/hs_{code}/last.js"
COMPANY_SURVEY_API = "https://emweb.securities.eastmoney.com/PC_HSF10/CompanySurvey/PageAjax?code={market_code}"

HTML = r'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>A股财务望远镜</title><style>
:root{--bg:#07111f;--panel:#0e1b2d;--panel2:#13243b;--line:#263a55;--text:#edf4ff;--muted:#8fa5c2;--blue:#5ca8ff;--cyan:#64dfdf;--green:#65d6a6;--red:#ff7a90;--amber:#ffc857}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px Arial,"PingFang SC",sans-serif}button,input{font:inherit}.shell{min-height:100vh;display:grid;grid-template-columns:260px 1fr}.side{border-right:1px solid var(--line);padding:24px 18px;background:#091525}.brand{font-size:20px;font-weight:700}.tag{color:var(--muted);font-size:12px;margin:6px 0 28px}.side h3{font-size:12px;letter-spacing:.12em;color:var(--muted);margin:20px 8px 10px}.listrow{display:grid;grid-template-columns:1fr 28px;gap:3px;align-items:center}.fav{width:100%;display:flex;justify-content:space-between;align-items:center;padding:11px 8px 11px 12px;border:0;border-radius:8px;color:var(--text);background:transparent;cursor:pointer;text-align:left;min-width:0}.fav:hover,.fav.active{background:var(--panel2)}.fav small{color:var(--muted);margin-left:6px}.remove{border:0;background:transparent;color:var(--muted);width:28px;height:28px;border-radius:6px;cursor:pointer;font-size:18px;line-height:1}.remove:hover{background:#3a1d2a;color:var(--red)}.empty{color:var(--muted);padding:12px}.main{padding:16px 22px;overflow:hidden}.top{display:flex;gap:12px;align-items:center}.searchbox{position:relative;flex:1;max-width:700px}.searchbox input{width:100%;background:var(--panel);border:1px solid var(--line);color:var(--text);padding:13px 16px;border-radius:9px;outline:none}.searchbox input:focus{border-color:var(--blue)}.results{position:absolute;z-index:9;top:49px;left:0;right:0;background:var(--panel2);border:1px solid var(--line);border-radius:8px;overflow:hidden}.result{padding:11px 14px;cursor:pointer;display:flex;justify-content:space-between}.result:hover{background:#1b3352}.btn{border:1px solid var(--line);background:var(--panel2);color:var(--text);padding:11px 14px;border-radius:8px;cursor:pointer}.btn:hover{border-color:var(--blue)}.btn.primary{background:var(--blue);border-color:var(--blue);color:#051120;font-weight:700}.status{min-height:20px;color:var(--muted);padding:7px 2px}.hero{display:flex;justify-content:space-between;align-items:flex-end;margin:8px 0 10px}.company h1{font-size:26px;margin:0 0 4px}.company p{color:var(--muted);margin:0;font-size:12px}.badge{padding:5px 9px;border-radius:20px;background:#17324d;color:var(--cyan);font-size:12px}.cards{display:grid;grid-template-columns:repeat(10,minmax(88px,1fr));gap:7px}.card{background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:11px 12px;min-width:0}.card .label{color:var(--muted);font-size:11px;display:flex;align-items:center;gap:5px;white-space:nowrap}.card .value{font-size:20px;font-weight:700;margin:7px 0 3px;white-space:nowrap}.card .year{color:var(--muted);font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.info{display:inline-flex;align-items:center;justify-content:center;width:15px;height:15px;border:1px solid var(--line);border-radius:50%;font-size:10px;color:var(--cyan);cursor:help;flex:none}.workspace{margin-top:9px;background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:11px 14px}.toolbar{display:flex;justify-content:space-between;gap:10px;align-items:center;margin-bottom:7px}.tabs{display:flex;gap:5px;flex-wrap:wrap}.tab{padding:5px 8px;border:1px solid var(--line);color:var(--muted);background:transparent;border-radius:6px;cursor:pointer;font-size:11px}.tab.active{color:#061525;background:var(--cyan);border-color:var(--cyan)}svg{width:100%;height:285px;display:block}.axis{stroke:#38506d;stroke-width:1}.grid{stroke:#203650;stroke-width:1}.line{fill:none;stroke:var(--cyan);stroke-width:3}.dot{fill:var(--cyan)}.price-line{fill:none;stroke:var(--amber);stroke-width:2.5}.price-dot{fill:var(--amber)}.legend{display:inline-flex;align-items:center;gap:10px;color:var(--muted);font-size:11px}.legend i{display:inline-block;width:18px;height:3px;border-radius:2px}.chart-label{fill:var(--muted);font-size:11px}.tooltip{position:fixed;display:none;background:#06101d;border:1px solid var(--line);padding:8px;border-radius:6px;pointer-events:none}.profile{margin-top:9px;background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:0 14px}.profile summary{cursor:pointer;padding:11px 0;font-weight:700;list-style:none;display:flex;justify-content:space-between;align-items:center}.profile summary::-webkit-details-marker{display:none}.profile summary:after{content:'展开';color:var(--cyan);font-size:11px;font-weight:400}.profile[open] summary:after{content:'收起'}.profile-body{border-top:1px solid var(--line);padding:12px 0 14px;line-height:1.75}.profile-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}.profile-item{background:var(--panel2);border-radius:7px;padding:10px 12px}.profile-item strong{display:block;color:var(--cyan);font-size:12px;margin-bottom:4px}.profile-meta{display:flex;justify-content:space-between;color:var(--muted);font-size:11px;margin-top:10px}.profile-refresh{border:1px solid var(--line);background:transparent;color:var(--muted);border-radius:6px;padding:4px 8px;cursor:pointer}.profile-refresh:hover{color:var(--text);border-color:var(--blue)}.address-line{display:grid;grid-template-columns:110px 1fr;gap:8px;margin:3px 0}.address-line span:first-child{color:var(--muted)}.holder-wrap{overflow:auto;margin-top:10px}.holder-table{width:100%;border-collapse:collapse;min-width:820px}.holder-table th,.holder-table td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap;font-size:12px}.holder-table th{color:var(--muted);font-weight:400}.holder-table th:first-child,.holder-table td:first-child{text-align:left;white-space:normal;min-width:260px}.forecast{margin-top:9px;background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:11px 14px}.forecast-summary{color:var(--muted);font-size:11px;line-height:1.7;margin-bottom:8px}.forecast-table{width:100%;border-collapse:collapse;margin-top:8px}.forecast-table th,.forecast-table td{padding:7px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap;font-size:12px}.forecast-table th{color:var(--muted);font-weight:400}.forecast-table th:first-child,.forecast-table td:first-child{text-align:left}.fc-opt{color:var(--green)}.fc-neu{color:var(--cyan)}.fc-pes{color:var(--red)}.tablewrap{overflow:auto;max-height:420px}.data-table{border-collapse:collapse;width:100%;min-width:800px}.data-table th,.data-table td{border-bottom:1px solid var(--line);padding:9px 10px;text-align:right;white-space:nowrap}.data-table th:first-child,.data-table td:first-child{text-align:left;position:sticky;left:0;background:var(--panel)}.data-table th{color:var(--muted);font-weight:400}.data-table th.metric-head{cursor:pointer;text-decoration:underline;text-decoration-style:dotted;text-underline-offset:3px}.data-table th.metric-head:hover{color:var(--cyan)}.modal-mask{position:fixed;inset:0;background:rgba(2,8,18,.78);z-index:99;display:flex;align-items:center;justify-content:center;padding:20px}.modal{width:min(560px,95vw);background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:20px}.modal h2{margin:0 0 14px;font-size:20px}.modal-row{display:grid;grid-template-columns:80px 1fr;gap:10px;padding:8px 0;border-bottom:1px solid var(--line);line-height:1.6}.modal-row span:first-child{color:var(--cyan)}.modal-close{margin-top:16px;float:right}.footer{color:var(--muted);font-size:12px;margin-top:14px}.side-nav{display:grid;gap:7px;margin:0 0 24px}.nav-btn{width:100%;border:1px solid transparent;background:transparent;color:var(--muted);padding:11px 12px;border-radius:8px;text-align:left;cursor:pointer;font-weight:700}.nav-btn:hover,.nav-btn.active{background:var(--panel2);border-color:var(--line);color:var(--text)}.ranking-view{min-width:0}.rank-head{display:flex;justify-content:space-between;gap:18px;align-items:flex-end;margin:10px 0 16px}.rank-head h1{margin:0 0 6px;font-size:26px}.rank-head p{margin:0;color:var(--muted)}.horizon-tabs{display:flex;gap:7px}.horizon-btn{min-width:64px}.rank-controls{display:flex;gap:10px;align-items:center;margin-bottom:12px}.rank-search{flex:1;max-width:420px;background:var(--panel);border:1px solid var(--line);color:var(--text);padding:11px 13px;border-radius:8px;outline:none}.rank-search:focus{border-color:var(--blue)}.rank-summary{color:var(--muted);font-size:12px}.ranking-table{width:100%;border-collapse:collapse;min-width:1080px}.ranking-table th,.ranking-table td{padding:10px 9px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}.ranking-table th{position:sticky;top:0;background:var(--panel);color:var(--muted);font-weight:400;cursor:pointer;z-index:2}.ranking-table th:hover{color:var(--cyan)}.ranking-table th:nth-child(2),.ranking-table td:nth-child(2){text-align:left}.ranking-table tbody tr{cursor:pointer}.ranking-table tbody tr:hover{background:var(--panel2)}.ranking-table tr.top1{background:rgba(255,200,87,.12)}.ranking-table tr.top2{background:rgba(100,223,223,.09)}.ranking-table tr.top3{background:rgba(92,168,255,.08)}.rank-no{font-weight:700;color:var(--muted)}.top1 .rank-no{color:var(--amber)}.top2 .rank-no{color:var(--cyan)}.top3 .rank-no{color:var(--blue)}.score{font-size:16px;font-weight:700;color:var(--cyan)}.coverage{display:inline-flex;align-items:center;gap:6px}.coverage-bar{width:52px;height:5px;background:var(--line);border-radius:4px;overflow:hidden}.coverage-bar i{display:block;height:100%;background:var(--green)}.risk-tags{display:flex;gap:4px;flex-wrap:wrap;justify-content:flex-end}.risk-tag{display:inline-block;padding:3px 6px;border-radius:12px;background:#3a1d2a;color:var(--red);font-size:10px}.risk-tag.ok{background:#15362f;color:var(--green)}.method-box{margin-top:12px;background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:14px;line-height:1.7;color:var(--muted)}.method-box strong{color:var(--text)}.hidden{display:none!important}@media(max-width:900px){.shell{grid-template-columns:1fr}.side{border:0;border-bottom:1px solid var(--line)}.main{padding:20px}.cards{grid-template-columns:repeat(2,1fr)}.rank-head{align-items:flex-start;flex-direction:column}}
</style></head><body><div class="shell"><aside class="side"><div class="brand">A股财务望远镜</div><div class="tag">30年核心指标 · 本地持久缓存</div><nav class="side-nav"><button id="dashboardNav" class="nav-btn active" onclick="showDashboard()">单股看板</button><button id="rankingNav" class="nav-btn" onclick="showRankings()">收藏评分</button></nav><h3>收藏股票</h3><div id="favorites"></div><h3>已缓存</h3><div id="cached"></div></aside><main class="main"><div id="dashboardView"><div class="top"><div class="searchbox"><input id="search" placeholder="输入股票名称或6位代码，如：泸州老窖 / 000568" autocomplete="off"><div id="results" class="results hidden"></div></div><button id="refresh" class="btn">重新拉取</button><button id="exportBtn" class="btn">导出Excel</button><button id="favoriteBtn" class="btn primary">收藏</button></div><div id="status" class="status">搜索股票开始查看。输入代码时可直接回车。</div><section id="content" class="hidden"><div class="hero"><div class="company"><h1 id="name"></h1><p><span id="code"></span> · 数据来源：同花顺F10 · <span id="updated"></span></p></div><span id="cacheBadge" class="badge"></span></div><div id="cards" class="cards"></div><div class="workspace"><div class="toolbar"><div><strong>年度趋势</strong><span class="legend"><span><i style="background:var(--cyan)"></i>财务指标</span><span><i style="background:var(--amber)"></i>股价（右轴）</span></span></div><div id="tabs" class="tabs"></div></div><svg id="chart" viewBox="0 0 1000 340" preserveAspectRatio="none"></svg><div id="tip" class="tooltip"></div></div><div id="forecastBox" class="forecast hidden"></div><details id="profileBox" class="profile"><summary>公司与主业介绍</summary><div id="profileContent" class="profile-body"><div class="empty">正在加载公司介绍…</div></div></details><div class="workspace"><div class="toolbar"><strong>核心指标明细</strong><span style="color:var(--muted)">最近30个完整年度 + 最新报告期</span></div><div class="tablewrap"><table id="table" class="data-table"></table></div></div><div class="footer">本工具仅供研究与数据查看，不构成投资建议。公开接口可能调整，刷新失败时会优先保留本地缓存。</div></section></div><section id="rankingView" class="ranking-view hidden"><div class="rank-head"><div><h1>收藏股完整评分排名</h1><p>基于全部收藏股票的横截面百分位评分，缺失项自动降权，不以零值替代。</p></div><div id="horizonTabs" class="horizon-tabs"><button class="btn horizon-btn active" data-horizon="1y">1年</button><button class="btn horizon-btn" data-horizon="5y">5年</button><button class="btn horizon-btn" data-horizon="10y">10年</button></div></div><div class="rank-controls"><input id="rankSearch" class="rank-search" placeholder="搜索收藏股名称或代码"><span id="rankSummary" class="rank-summary"></span></div><div class="workspace"><div class="tablewrap" style="max-height:calc(100vh - 230px)"><table id="rankingTable" class="ranking-table"></table></div></div><div id="rankingMethod" class="method-box"></div><div class="footer">评分仅用于收藏池内部比较，不构成投资建议。样本、数据完整度和行业会影响相对排名。</div></section></main></div><div id="metricModal" class="modal-mask hidden" onclick="if(event.target===this)closeMetricInfo()"><div class="modal"><h2 id="metricModalTitle"></h2><div id="metricModalBody"></div><button class="btn modal-close" onclick="closeMetricInfo()">关闭</button><div style="clear:both"></div></div></div><script>
const $=s=>document.querySelector(s);let current=null,metric='revenue',rankingHorizon='1y',rankingRows=[],rankingSort={key:'rank',dir:1};const meta={revenue:['营业总收入','亿元'],revenue_growth:['营业收入增速','%'],net_profit:['归母净利润','亿元'],net_profit_growth:['净利润增速','%'],deducted_profit:['扣非净利润','亿元'],gross_margin:['销售毛利率','%'],net_margin:['销售净利率','%'],roe:['净资产收益率','%'],operating_cash_flow:['每股经营现金流','元/股'],receivable_days:['应收账款回款天数','天'],contract_liability:['合同负债','亿元'],contract_liability_growth:['合同负债增速','%'],ocf_to_profit:['经营现金流/净利润','%'],free_cash_flow:['自由现金流','亿元'],roic:['ROIC','%'],capital_expenditure:['资本开支','亿元'],interest_debt_ratio:['有息负债率','%'],interest_coverage:['利息保障倍数','倍'],enterprise_value:['企业价值EV','亿元'],dcf_per_share:['未来现金流折现','元/股'],debt_ratio:['资产负债率','%'],dividend_yield:['股息率（最新期TTM）','%']};const help={revenue:'公司在报告期内取得的营业总收入；中报/季报为年初至期末累计值。',revenue_growth:'营业总收入相对上年同期的增长率。',net_profit:'归属于母公司股东的净利润；中报/季报为累计值。',net_profit_growth:'归母净利润相对上年同期的增长率。',deducted_profit:'扣除非经常性损益后的归母净利润。',gross_margin:'（营业收入－营业成本）÷营业收入。',net_margin:'净利润÷营业总收入。',roe:'净资产收益率，衡量股东权益的盈利效率。',operating_cash_flow:'每股经营活动现金流；中报/季报为累计值。',receivable_days:'应收账款周转天数，反映从确认赊销收入到收回款项的平均时间；通常越短代表回款效率越高。',enterprise_value:'标准企业价值EV：报告期总市值加有息负债，再减去货币资金，单位亿元。',dcf_per_share:'未来现金流折现每股价值：以最新完整年报EPS近似现金流，按中性增速预测5年并加终值折现；仅最新报告期展示。',contract_liability:'合同负债，通常代表已收款但尚未确认收入的履约义务，单位亿元。',contract_liability_growth:'合同负债相较上年同期的增长率。',ocf_to_profit:'经营活动现金流量净额÷归母净利润，衡量利润转化为现金的质量。',free_cash_flow:'自由现金流＝经营活动现金流量净额－资本开支，单位亿元。',roic:'税后营业利润÷投入资本，衡量资本投入创造经营回报的效率。',capital_expenditure:'购建固定资产、无形资产和其他长期资产支付的现金，单位亿元。',interest_debt_ratio:'有息负债÷总资产，反映债务融资压力。',interest_coverage:'息税前利润÷利息费用，衡量偿付利息的能力。',debt_ratio:'负债合计÷资产合计。',dividend_yield:'完整年度沿用同花顺税前分红率；最新报告期按最近365天已实施每股现金分红合计÷同花顺最新收盘价。',dynamic_pe:'同花顺动态市盈率原始值：总市值÷按最新报告期推算的全年净利润。',total_return_cagr:'以后复权月线首末收盘价计算，近似反映现金分红和送转再投资后的上市以来复合年化总回报。',historical_total_return:'以后复权期末值÷期初值－1，反映上市以来含现金分红和送转影响的累计总回报。'};const info=k=>`<span class="info" title="${help[k]||''}" onclick="event.stopPropagation();showMetricInfo('${k}')">?</span>`;const formulas={revenue:'财务报表营业总收入',revenue_growth:'本期营业总收入÷上年同期营业总收入－1',net_profit:'归属于母公司股东的净利润',net_profit_growth:'本期归母净利润÷上年同期归母净利润－1',deducted_profit:'归母净利润－非经常性损益',gross_margin:'（营业收入－营业成本）÷营业收入',net_margin:'净利润÷营业总收入',roe:'净利润÷平均净资产',operating_cash_flow:'经营活动现金流量净额÷期末总股本',receivable_days:'报告期天数÷应收账款周转率',contract_liability:'资产负债表合同负债',contract_liability_growth:'本期合同负债÷上年同期合同负债－1',ocf_to_profit:'经营活动现金流量净额÷归母净利润',free_cash_flow:'经营活动现金流量净额－购建长期资产支付的现金',roic:'税后营业利润÷（股东权益＋有息负债－货币资金）',capital_expenditure:'购建固定资产、无形资产及其他长期资产支付的现金',interest_debt_ratio:'（短期借款＋长期借款＋应付债券＋一年内到期非流动负债）÷总资产',interest_coverage:'（利润总额＋利息费用）÷利息费用',enterprise_value:'报告期股价×总股本＋有息负债－货币资金',dcf_per_share:'未来5年每股现金流现值＋终值现值',debt_ratio:'负债合计÷资产合计',dividend_yield:'近365天已实施每股现金分红合计÷最新收盘价'};const interpretations={revenue:'观察公司经营规模及需求变化，需结合增速和现金流判断质量。',revenue_growth:'持续为正表示规模扩张；需关注是否依赖降价、赊销或并购。',net_profit:'反映股东最终获得的经营成果，应结合扣非利润与现金流验证。',net_profit_growth:'高于收入增速可能来自利润率提升；长期低于收入增速表示盈利承压。',deducted_profit:'更接近主营业务盈利能力，可剔除资产处置、补贴等一次性因素。',gross_margin:'体现产品定价权和成本控制；持续下降可能意味着竞争或成本压力。',net_margin:'反映每单位收入最终形成多少利润。',roe:'衡量股东资本回报；需结合负债水平判断高ROE是否依赖杠杆。',operating_cash_flow:'衡量每股对应的经营现金创造能力。',receivable_days:'通常越短回款越快；持续上升可能意味着客户质量或收入确认风险。',contract_liability:'常用于观察客户预付款和未来收入储备，但并非所有行业都适用。',contract_liability_growth:'快于收入增长通常说明订单或预收改善，下降可能意味着需求或渠道备货走弱。',ocf_to_profit:'长期接近或高于100%通常说明利润含金量较好。',free_cash_flow:'持续为正代表经营现金可以覆盖长期投资，并支持还债、分红或回购。',roic:'长期高于资本成本才真正创造企业价值。',capital_expenditure:'反映扩产和长期资产投入，需要结合未来收入及ROIC评价效果。',interest_debt_ratio:'越高代表利率及再融资风险越大，不同行业合理水平差异明显。',interest_coverage:'数值越高偿息能力越强；接近1意味着经营利润仅勉强覆盖利息。',enterprise_value:'用于跨资本结构比较企业整体经营资产价值。',dcf_per_share:'理论内在价值，对增速、折现率和永续增长率非常敏感。',debt_ratio:'反映总资产中由负债融资的比例。',dividend_yield:'反映现金分红相对当前股价的收益水平，需判断分红是否由自由现金流覆盖。'};function showMetricInfo(k){const m=meta[k]||[k,''];$('#metricModalTitle').textContent=m[0];$('#metricModalBody').innerHTML=`<div class="modal-row"><span>定义</span><span>${esc(help[k]||'暂无说明')}</span></div><div class="modal-row"><span>公式</span><span>${esc(formulas[k]||'直接取自财务报表或公开行情')}</span></div><div class="modal-row"><span>单位</span><span>${esc(m[1]||'—')}</span></div><div class="modal-row"><span>解读</span><span>${esc(interpretations[k]||'需结合行业、历史趋势和其他财务指标综合判断。')}</span></div>`;$('#metricModal').classList.remove('hidden')}function closeMetricInfo(){$('#metricModal').classList.add('hidden')}
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeMetricInfo()});
function status(t,bad=false){$('#status').textContent=t;$('#status').style.color=bad?'var(--red)':'var(--muted)'}function fmt(v,k){if(v==null)return'—';return (['revenue_growth','net_profit_growth','gross_margin','net_margin','roe','contract_liability_growth','ocf_to_profit','roic','interest_debt_ratio','debt_ratio','dividend_yield'].includes(k)?(v*100).toFixed(2):Number(v).toFixed(2))+meta[k][1]}
async function api(url,opt){const r=await fetch(url,opt);const x=await r.json();if(!r.ok)throw Error(x.error||'请求失败');return x}
async function refreshLists(){const [f,c]=await Promise.all([api('/api/favorites'),api('/api/cached')]);$('#favorites').innerHTML=f.length?f.map(x=>`<div class="listrow"><button class="fav" onclick="loadStock('${x.code}')"><span>${x.name||x.code}</span><small>${x.code}</small></button><button class="remove" title="移除收藏" onclick="removeFavorite('${x.code}')">×</button></div>`).join(''):'<div class="empty">暂无收藏</div>';$('#cached').innerHTML=c.length?c.map(x=>`<div class="listrow"><button class="fav" onclick="loadStock('${x.code}')"><span>${x.name||x.code}</span><small>${x.code}</small></button><button class="remove" title="删除本地缓存" onclick="removeCache('${x.code}')">×</button></div>`).join(''):'<div class="empty">暂无缓存</div>'}
async function removeFavorite(code){if(!confirm('移除该收藏股票？'))return;try{await api('/api/favorites/'+code,{method:'DELETE'});if(current?.code===code){current.is_favorite=false;$('#favoriteBtn').textContent='收藏'}await refreshLists();status('已移除收藏。')}catch(e){status(e.message,true)}}
async function removeCache(code){if(!confirm('删除该股票的本地缓存？下次查看时会重新联网获取。'))return;try{await api('/api/cached/'+code,{method:'DELETE'});await refreshLists();if(current?.code===code)status('当前股票的本地缓存已删除；页面数据仍保留，重新打开时将联网获取。')}catch(e){status(e.message,true)}}
let timer,searchSeq=0,stockSeq=0;
function directCode(q){if(/^\d{6}$/.test(q))return q;const m=q.match(/^(?:HK\.?)?(\d{1,5})(?:\.HK)?$/i);return m&&Number(m[1])?m[1].padStart(5,'0')+'.HK':null}
$('#search').addEventListener('input',e=>{clearTimeout(timer);++searchSeq;const q=e.target.value.trim();if(!q){$('#results').classList.add('hidden');return}timer=setTimeout(()=>search(q),250)});
$('#search').addEventListener('keydown',e=>{if(e.key!=='Enter'||e.isComposing)return;clearTimeout(timer);const q=e.target.value.trim(),code=directCode(q);if(code)loadStock(code);else if(q)search(q)});
async function search(q){const seq=++searchSeq;try{const xs=await api('/api/search?q='+encodeURIComponent(q));if(seq!==searchSeq)return;$('#results').innerHTML=xs.map(x=>`<div class="result" onclick="loadStock('${x.code}')"><span>${esc(x.name)}</span><small>${esc(x.code)} · ${esc(x.market)}</small></div>`).join('')||'<div class="empty">未找到 A 股或港股股票</div>';$('#results').classList.remove('hidden')}catch(e){if(seq===searchSeq)status(e.message,true)}}
async function loadStock(code,force=false){const seq=++stockSeq;++searchSeq;clearTimeout(timer);showDashboard();$('#results').classList.add('hidden');status(force?'正在联网刷新财报与行情…':'正在读取本地缓存或联网拉取…');try{const data=await api('/api/financials/'+encodeURIComponent(code)+(force?'?refresh=1':''));if(seq!==stockSeq)return;current=data;render();loadProfile(data.code,false);refreshLists();status(data.warning|| (data.from_cache?'已从本地 SQLite 缓存读取。':'已联网取数并保存到本地 SQLite。'),Boolean(data.warning))}catch(e){if(seq===stockSeq)status(e.message,true)}}
function showDashboard(){$('#dashboardView').classList.remove('hidden');$('#rankingView').classList.add('hidden');$('#dashboardNav').classList.add('active');$('#rankingNav').classList.remove('active')}
async function showRankings(){$('#dashboardView').classList.add('hidden');$('#rankingView').classList.remove('hidden');$('#dashboardNav').classList.remove('active');$('#rankingNav').classList.add('active');await loadRankings()}
async function loadRankings(){const table=$('#rankingTable');table.innerHTML='<tbody><tr><td class="empty">正在计算全部收藏评分…</td></tr></tbody>';try{const data=await api('/api/favorite-rankings?horizon='+rankingHorizon);rankingRows=data.rankings||[];$('#rankingMethod').innerHTML=`<strong>${esc(data.horizon_label||rankingHorizon)}评分方法</strong><br>${esc(data.methodology||'')}<br><span>覆盖率表示该股票可参与计算的指标权重占比；最终分数已按覆盖率轻度折减。</span>`;renderRankings()}catch(e){table.innerHTML=`<tbody><tr><td class="empty">${esc(e.message)}</td></tr></tbody>`;$('#rankingMethod').textContent='评分加载失败。'}}
function rankFmt(v,type){if(v==null||!Number.isFinite(Number(v)))return'—';if(type==='pct')return(Number(v)*100).toFixed(1)+'%';if(type==='num')return Number(v).toFixed(2);return String(v)}
function renderRankings(){const q=$('#rankSearch').value.trim().toLowerCase();let rows=rankingRows.filter(x=>!q||String(x.code).includes(q)||String(x.name||'').toLowerCase().includes(q));const {key,dir}=rankingSort;rows=rows.slice().sort((a,b)=>{let av=a[key],bv=b[key];if(key==='name')return dir*String(av||'').localeCompare(String(bv||''),'zh-CN');av=av==null?(dir>0?Infinity:-Infinity):Number(av);bv=bv==null?(dir>0?Infinity:-Infinity):Number(bv);return dir*(av-bv)});const cols=[['rank','排名'],['name','股票'],['score','综合评分'],['coverage','覆盖率'],['growth','增长'],['quality','质量'],['cashflow','现金流'],['valuation','估值/回报'],['risk_tags','风险标签']];const arrow=k=>rankingSort.key===k?(rankingSort.dir>0?' ▲':' ▼'):'';let h='<thead><tr>'+cols.map(c=>`<th data-sort="${c[0]}">${c[1]}${arrow(c[0])}</th>`).join('')+'</tr></thead><tbody>';h+=rows.map(x=>`<tr class="${x.rank<=3?'top'+x.rank:''}" onclick="loadStock('${x.code}')"><td class="rank-no">${x.rank}</td><td><strong>${esc(x.name||x.code)}</strong><br><small style="color:var(--muted)">${x.code}</small></td><td class="score">${rankFmt(x.score,'num')}</td><td><span class="coverage"><span class="coverage-bar"><i style="width:${Math.round((x.coverage||0)*100)}%"></i></span>${rankFmt(x.coverage,'pct')}</span></td><td>${rankFmt(x.growth,'pct')}</td><td>${rankFmt(x.quality,'pct')}</td><td>${rankFmt(x.cashflow,'pct')}</td><td>${rankFmt(x.valuation,'pct')}</td><td><span class="risk-tags">${(x.risk_tags||[]).length?(x.risk_tags||[]).map(t=>`<span class="risk-tag">${esc(t)}</span>`).join(''):'<span class="risk-tag ok">未触发</span>'}</span></td></tr>`).join('');if(!rows.length)h+='<tr><td colspan="9" class="empty">暂无匹配的收藏股票</td></tr>';$('#rankingTable').innerHTML=h+'</tbody>';$('#rankSummary').textContent=`显示 ${rows.length} / ${rankingRows.length} 只收藏股`;$('#rankingTable').querySelectorAll('th[data-sort]').forEach(th=>th.onclick=()=>{const k=th.dataset.sort;if(k==='risk_tags')return;if(rankingSort.key===k)rankingSort.dir*=-1;else rankingSort={key:k,dir:k==='rank'||k==='name'?1:-1};renderRankings()})}
function esc(s){return String(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function loadProfile(code,force=false){const box=$('#profileContent');box.innerHTML='<div class="empty">正在联网获取公司介绍、地址与股东信息…</div>';try{const p=await api('/api/company-profile/'+code+(force?'?refresh=1':''));const rows=(p.top_shareholders||[]).map((h,i)=>`<tr><td>${i+1}. ${esc(h.name)}</td><td>${esc(h.shares)}</td><td>${esc(h.ratio)}</td><td>${esc(h.change)}</td><td>${esc(h.change_ratio)}</td></tr>`).join('');box.innerHTML=`<div>${esc(p.summary||p.introduction||'暂无介绍')}</div><div class="profile-grid"><div class="profile-item"><strong>主营业务</strong>${esc(p.business||'暂无')}</div><div class="profile-item"><strong>主要产品 / 业务类别</strong>${esc(p.products||'暂无')}</div><div class="profile-item"><strong>总部与注册地址</strong><div class="address-line"><span>注册地址</span><span>${esc(p.registered_address||'暂未披露')}</span></div><div class="address-line"><span>办公地址</span><span>${esc(p.office_address||'暂未披露')}</span></div><div class="address-line"><span>所属地区 / 官网</span><span>${esc(p.region||'—')} · ${esc(p.website||'—')}</span></div></div><div class="profile-item"><strong>经营现状 · ${esc(p.analysis_period||'最新报告期')}</strong>${esc(p.current_status||'暂无')}</div><div class="profile-item"><strong>未来发展前景</strong>${esc(p.outlook||'暂无')}</div><div class="profile-item"><strong>主要风险</strong>${esc(p.risks||'暂无')}<div style="color:var(--muted);font-size:11px;margin-top:5px">${esc(p.analysis_note||'')}</div></div><div class="profile-item" style="grid-column:1/-1"><strong>最新十大股东 · ${esc(p.shareholder_period||'最新报告期')}</strong><div style="color:var(--muted);font-size:11px">${esc(p.shareholder_summary||'')}</div><div class="holder-wrap"><table class="holder-table"><thead><tr><th>股东名称</th><th>持股数量</th><th>持股比例</th><th>持股变化</th><th>变动比例</th></tr></thead><tbody>${rows||'<tr><td colspan="5">暂无数据</td></tr>'}</tbody></table></div></div></div><div class="profile-meta"><span>来源：同花顺公司资料、股东研究及公开公司概况 · 更新于 ${esc(p.updated_at)}</span><button class="profile-refresh" onclick="loadProfile('${code}',true)">联网刷新分析</button></div>`;if(p.warning)status(p.warning,true)}catch(e){box.innerHTML=`<div class="empty">公司分析获取失败：${esc(e.message)}</div>`}}
function render(){const d=current;$('#content').classList.remove('hidden');$('#name').textContent=d.name;$('#code').textContent=d.code;$('#updated').textContent='更新于 '+d.updated_at;$('#cacheBadge').textContent=d.from_cache?'本地缓存':'网络更新';const last=d.years.length-1;const ks=['revenue','revenue_growth','net_profit','net_profit_growth','gross_margin','roe','dividend_yield'];let cards=ks.map(k=>`<div class="card"><div class="label">${meta[k][0]}${info(k)}</div><div class="value">${fmt(d.metrics[k]?.[last],k)}</div><div class="year">${d.years[last]||'—'}${/^\d{4}$/.test(d.years[last]||'')?' 年':''}</div></div>`).join('');cards+=`<div class="card"><div class="label">动态市盈率${info('dynamic_pe')}</div><div class="value">${d.dynamic_pe==null?'—':Number(d.dynamic_pe).toFixed(2)+'倍'}</div><div class="year">同花顺实时估值 · ${d.quote_time||'最新'}</div></div>`;const p=d.total_return_period||[];cards+=`<div class="card"><div class="label">复合年化总收益率${info('total_return_cagr')}</div><div class="value">${d.total_return_cagr==null?'—':(d.total_return_cagr*100).toFixed(2)+'%'}</div><div class="year">${p[0]&&p[1]?p[0]+' 至 '+p[1]:'全周期'}</div></div>`;cards+=`<div class="card"><div class="label">历史累计总收益率${info('historical_total_return')}</div><div class="value">${d.historical_total_return==null?'—':(d.historical_total_return*100).toFixed(0)+'%'}</div><div class="year">${p[0]&&p[1]?p[0]+' 至 '+p[1]:'全周期'}</div></div>`;$('#cards').innerHTML=cards;renderTabs();renderChart();renderForecast();renderTable();$('#favoriteBtn').textContent=d.is_favorite?'取消收藏':'收藏'}function renderTabs(){$('#tabs').innerHTML=Object.keys(meta).map(k=>`<button class="tab ${k===metric?'active':''}" onclick="metric='${k}';renderTabs();renderChart()">${meta[k][0]}</button>`).join('')}
function renderChart(){
 const svg=$('#chart'),vals=current.metrics[metric]||[],prices=(current.report_prices||[]).slice(0,vals.length);
 const pts=vals.map((v,i)=>v==null?null:{v:Number(v),i}).filter(Boolean),pricePts=prices.map((v,i)=>v==null?null:{v:Number(v),i}).filter(Boolean);
 if(!pts.length&&!pricePts.length){svg.innerHTML='<text x="500" y="170" text-anchor="middle" class="chart-label">暂无数据</text>';return}
 let min=pts.length?Math.min(...pts.map(p=>p.v)):0,max=pts.length?Math.max(...pts.map(p=>p.v)):1,pmin=pricePts.length?Math.min(...pricePts.map(p=>p.v)):0,pmax=pricePts.length?Math.max(...pricePts.map(p=>p.v)):1;
 if(max===min){max+=1;min-=1}if(pmax===pmin){pmax+=1;pmin=Math.max(0,pmin-1)}
 const x=i=>65+i*(870/Math.max(1,vals.length-1)),y=v=>285-(v-min)*(240/(max-min)),py=v=>285-(v-pmin)*(240/(pmax-pmin));
 const isPct=['revenue_growth','net_profit_growth','gross_margin','net_margin','roe','contract_liability_growth','ocf_to_profit','roic','interest_debt_ratio','debt_ratio','dividend_yield'].includes(metric);let h='';
 for(let i=0;i<5;i++){let yy=45+i*60,val=max-(max-min)*i/4,pval=pmax-(pmax-pmin)*i/4;h+=`<line class="grid" x1="65" y1="${yy}" x2="935" y2="${yy}"/><text class="chart-label" x="57" y="${yy+4}" text-anchor="end">${(isPct?val*100:val).toFixed(1)}</text><text x="943" y="${yy+4}" fill="var(--amber)" font-size="11">${pval.toFixed(2)}</text>`}
 h+=`<line class="axis" x1="65" y1="285" x2="935" y2="285"/><text class="chart-label" x="65" y="18">${meta[metric][0]}（${meta[metric][1]}）</text><text x="935" y="18" text-anchor="end" fill="var(--amber)" font-size="11">不复权收盘价（元）</text>`;
 const drawSegments=(series,yfn,cls)=>{let parts=[],seg=[];series.forEach((v,i)=>{if(v==null){if(seg.length)parts.push(seg),seg=[]}else seg.push(`${x(i)},${yfn(Number(v))}`)});if(seg.length)parts.push(seg);parts.forEach(p=>h+=`<polyline class="${cls}" points="${p.join(' ')}"/>`)};
 drawSegments(vals,y,'line');drawSegments(prices,py,'price-line');
 vals.forEach((v,i)=>{if(v!=null)h+=`<circle class="dot" cx="${x(i)}" cy="${y(Number(v))}" r="3.5"><title>${current.years[i]}：${fmt(v,metric)}</title></circle>`});
 prices.forEach((v,i)=>{if(v!=null)h+=`<circle class="price-dot" cx="${x(i)}" cy="${py(Number(v))}" r="3"><title>${current.years[i]}：不复权股价 ${Number(v).toFixed(2)}元（${current.price_dates?.[i]||'报告期末'}）</title></circle>`});
 vals.forEach((_,i)=>{if(i%Math.ceil(vals.length/10)===0||i===vals.length-1)h+=`<text class="chart-label" x="${x(i)}" y="310" text-anchor="middle">${current.years[i]}</text>`});svg.innerHTML=h
}
function renderForecast(){
 const box=$('#forecastBox'),fc=current.price_forecast;if(!fc||!fc.methods){box.classList.add('hidden');return}box.classList.remove('hidden');
 const yrs=fc.years||[],methods=fc.methods||{},composite=fc.composite||[],actual=fc.latest_actual_price||((current.report_prices||[]).filter(Boolean).slice(-1)[0]);
 const methodKeys=['pe','peg','dividend','dcf','trend'];
 const colors={pe:'var(--cyan)',peg:'var(--green)',dividend:'var(--amber)',dcf:'#b794f4',trend:'var(--red)'};
 const allPrices=methodKeys.flatMap(k=>(methods[k]||{}).prices||[]).filter(v=>v!=null);
 if(!allPrices.length){box.classList.add('hidden');return}
 let min=Math.min(...allPrices),max=Math.max(...allPrices);if(actual){min=Math.min(min,actual);max=Math.max(max,actual)}if(max===min){max+=1;min-=1}
 const labels=['最新实际',...yrs],total=labels.length,x=i=>65+i*(870/Math.max(1,total-1)),y=v=>285-(v-min)*(240/(max-min));let h='';
 for(let i=0;i<5;i++){let yy=45+i*60,val=max-(max-min)*i/4;h+=`<line class="grid" x1="65" y1="${yy}" x2="935" y2="${yy}"/><text class="chart-label" x="57" y="${yy+4}" text-anchor="end">${val.toFixed(0)}</text>`}
 h+=`<line class="axis" x1="65" y1="285" x2="935" y2="285"/>`;
 if(actual)h+=`<circle cx="${x(0)}" cy="${y(actual)}" r="4" fill="var(--amber)"><title>最新实际不复权股价 ${actual.toFixed(2)}元</title></circle>`;
 methodKeys.forEach(k=>{const m=methods[k];if(!m||!m.prices.some(v=>v!=null))return;const pts=[];if(actual)pts.push(`${x(0)},${y(actual)}`);m.prices.forEach((v,i)=>{if(v!=null)pts.push(`${x(i+1)},${y(v)}`)});h+=`<polyline fill="none" stroke="${colors[k]}" stroke-width="2.5" points="${pts.join(' ')}"/>`;m.prices.forEach((v,i)=>{if(v!=null)h+=`<circle cx="${x(i+1)}" cy="${y(v)}" r="3.5" fill="${colors[k]}"><title>${yrs[i]}：${m.name} ${v.toFixed(2)}元</title></circle>`})});
 labels.forEach((lb,i)=>h+=`<text class="chart-label" x="${x(i)}" y="310" text-anchor="middle">${lb}</text>`);
 h+=`<text x="65" y="18" font-size="11" fill="var(--muted)">未来5年股价多模型预测</text><text x="935" y="18" text-anchor="end" font-size="11" fill="var(--amber)">不复权股价（元）</text>`;
 const legend=methodKeys.map(k=>`<span><i style="background:${colors[k]}"></i>${methods[k]?.name||k}</span>`).join('');
 const f2=n=>n==null?'—':Number(n).toFixed(2);
 const rows=yrs.map((yr,i)=>`<tr><td>${yr}</td>${methodKeys.map(k=>`<td>${f2(methods[k]?.prices?.[i])}</td>`).join('')}<td>${f2(composite[i]?.low)} - ${f2(composite[i]?.high)}</td><td>${f2(composite[i]?.median)}</td></tr>`).join('');
 const assumptions=methodKeys.map(k=>`${methods[k]?.name||k}：${esc(methods[k]?.assumption||'')}`).join('；');
 box.innerHTML=`<div class="toolbar"><strong>未来5年股价预测</strong><span class="legend">${legend}</span></div><svg id="forecastSvg" viewBox="0 0 1000 340" preserveAspectRatio="none" style="width:100%;height:285px;display:block"></svg><div class="forecast-summary">${esc(fc.method)}<br>基准EPS ${fc.current_eps}元 · 近5年净利润CAGR ${fc.base_cagr}% · 最新实际不复权股价 ${f2(actual)}元<br>${esc(assumptions)}<br><span style="color:var(--red)">${esc(fc.disclaimer)}</span></div><div class="holder-wrap"><table class="forecast-table"><thead><tr><th>年度</th>${methodKeys.map(k=>`<th>${methods[k]?.name||k}</th>`).join('')}<th>综合区间</th><th>综合中位</th></tr></thead><tbody>${rows}</tbody></table></div>`;
 const svg=$('#forecastSvg');if(svg)svg.innerHTML=h
}
function renderTable(){const ks=Object.keys(meta);let h='<thead><tr><th>报告期</th>'+ks.map(k=>`<th class="metric-head" data-metric="${k}" title="点击查看指标含义">${meta[k][0]} <span class="info">?</span></th>`).join('')+'</tr></thead><tbody>';for(let i=current.years.length-1;i>=0;i--)h+='<tr><td>'+current.years[i]+'</td>'+ks.map(k=>`<td>${fmt(current.metrics[k]?.[i],k)}</td>`).join('')+'</tr>';$('#table').innerHTML=h+'</tbody>';$('#table').querySelectorAll('th.metric-head').forEach(th=>th.addEventListener('click',()=>showMetricInfo(th.dataset.metric)))}
$('#refresh').onclick=()=>current&&loadStock(current.code,true);$('#exportBtn').onclick=()=>{if(!current){status('请先选择股票。',true);return}status('正在生成Excel，请稍候…');window.location.href='/api/export/'+current.code;setTimeout(()=>status('Excel已生成并开始下载。'),1200)};$('#favoriteBtn').onclick=async()=>{if(!current)return;try{await api('/api/favorites/'+current.code,{method:current.is_favorite?'DELETE':'POST'});current.is_favorite=!current.is_favorite;render();refreshLists()}catch(e){status(e.message,true)}};$('#rankSearch').addEventListener('input',renderRankings);$('#horizonTabs').querySelectorAll('[data-horizon]').forEach(btn=>btn.onclick=()=>{rankingHorizon=btn.dataset.horizon;rankingSort={key:'rank',dir:1};$('#horizonTabs').querySelectorAll('[data-horizon]').forEach(x=>x.classList.toggle('active',x===btn));loadRankings()});refreshLists();
</script></body></html>'''

# Retain the shared single-page UI and supply market-aware display labels.
for old, new in (
    ('A股财务望远镜', 'A股与港股财务望远镜'),
    ('输入股票名称或6位代码，如：泸州老窖 / 000568', '输入名称或代码：泸州老窖 / 000568 / 腾讯 / 00700.HK'),
    (' · 数据来源：同花顺F10 · <span id="updated">', ' · <span id="sourceLabel"></span> · <span id="updated">'),
    ('<div id="forecastBox"', '<div id="forecastHint" class="status hidden"></div><div id="forecastBox"'),
    ('${esc(help[k]||\'暂无说明\')}', "${esc((current?.market==='港股'?current.metric_notes?.[k]:null)||help[k]||'暂无说明')}"),
    ('${esc(formulas[k]||\'直接取自财务报表或公开行情\')}', "${esc(current?.market==='港股'&&k==='dynamic_pe'?'不复权股价÷近12个月每股盈利':formulas[k]||'直接取自财务报表或公开行情')}"),
    ('${esc(m[1]||\'—\')}', "${esc(metricUnit(k)||m[1]||'—')}"),
    ('function status(t,bad=false)', "const currencies={CNY:'人民币',HKD:'港元',USD:'美元',EUR:'欧元',SGD:'新元',GBP:'英镑',JPY:'日元',AUD:'澳元'};const currency=c=>currencies[c]||c||'币种未披露';const priceUnit=()=>current?.market==='港股'?currency(current.price_currency):'元';function metricUnit(k){const u=meta[k]?.[1]||(k==='dynamic_pe'?'倍':k.includes('return')?'%':'');if(current?.market!=='港股')return u;const c=currency(k==='dcf_per_share'?current.price_currency:current.financial_currency);return u==='亿元'?'亿'+c:u==='元/股'?c+'/股':u}function status(t,bad=false)"),
    ('+meta[k][1]}', '+metricUnit(k)}'),
    ('${x.name||x.code}', '${esc(x.name||x.code)}'),
    ("$('#code').textContent=d.code;", "$('#code').textContent=d.code+' · '+(d.market||'A股');$('#sourceLabel').textContent=d.market==='港股'?(d.source_label+' · 财报 '+currency(d.financial_currency)+' / 股价 '+priceUnit()):'同花顺F10';"),
    ('动态市盈率${info(\'dynamic_pe\')}', "${d.market==='港股'?'市盈率（TTM）':'动态市盈率'}${info('dynamic_pe')}"),
    ("同花顺实时估值 · ${d.quote_time||'最新'}", "${d.market==='港股'?'腾讯行情':'同花顺实时估值'} · ${esc(d.quote_time||'最新')}"),
    ('${meta[metric][1]}', '${metricUnit(metric)}'),
    ('不复权收盘价（元）</text>', '不复权收盘价（${esc(priceUnit())}）</text>'),
    ('不复权股价（元）</text>', '不复权股价（${esc(priceUnit())}）</text>'),
    ('${Number(v).toFixed(2)}元（', '${Number(v).toFixed(2)}${esc(priceUnit())}（'),
    ('${actual.toFixed(2)}元</title>', '${actual.toFixed(2)}${esc(priceUnit())}</title>'),
    ('${v.toFixed(2)}元</title>', '${v.toFixed(2)}${esc(priceUnit())}</title>'),
    ('${fc.current_eps}元', '${fc.current_eps}${esc(priceUnit())}'),
    ('${f2(actual)}元', '${f2(actual)}${esc(priceUnit())}'),
    ("const box=$('#forecastBox'),fc=current.price_forecast;", "const box=$('#forecastBox'),fc=current.price_forecast,hint=$('#forecastHint');hint.classList.toggle('hidden',current.market!=='港股'||!!fc);hint.textContent='股价预测：缺少可比的年度盈利、估值数据或汇率，暂不估算。';"),
    ('来源：同花顺公司资料、股东研究及公开公司概况 · 更新于', "来源：${esc(p.source_label||'同花顺公司资料、股东研究及公开公司概况')} · 更新于"),
    ('最新十大股东 · ${esc(p.shareholder_period', "${code.endsWith('.HK')?'最新主要股东':'最新十大股东'} · ${esc(p.shareholder_period"),
    ("const p=await api('/api/company-profile/'+code+(force?'?refresh=1':''));const rows", "const p=await api('/api/company-profile/'+code+(force?'?refresh=1':''));if(current?.code!==code)return;const rows"),
    ("catch(e){box.innerHTML=`<div class=\"empty\">公司分析获取失败", "catch(e){if(current?.code!==code)return;box.innerHTML=`<div class=\"empty\">公司分析获取失败"),
):
    HTML = HTML.replace(old, new)


def db_conn():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with DB_LOCK, db_conn() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS stocks(code TEXT PRIMARY KEY,name TEXT NOT NULL,payload TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS favorites(code TEXT PRIMARY KEY,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS company_profiles(code TEXT PRIMARY KEY,payload TEXT NOT NULL,updated_at TEXT NOT NULL);
        """)


def fetch(url, encoding="utf-8"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://basic.10jqka.com.cn/"})
    with urllib.request.urlopen(req, timeout=18) as r:
        return r.read().decode(encoding, errors="replace")


def parse_number(value):
    if value is False or value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    s = str(value).replace(",", "").strip()
    if s.endswith("%"):
        return float(s[:-1]) / 100
    for unit, factor in (("万亿", 10000), ("亿", 1), ("万", 0.0001)):
        if s.endswith(unit):
            return float(s[:-len(unit)]) * factor
    try:
        return float(s)
    except ValueError:
        return None


def extract_main(code):
    page = fetch(THS_PAGE.format(code=code), "gb18030")
    m = re.search(r'<[^>]+id=["\']main["\'][^>]*>(.*?)</[^>]+>', page, re.S | re.I)
    if not m:
        raise ValueError("同花顺页面未返回财务数据，股票代码可能无效或接口暂时受限")
    text = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
    data = json.loads(text)
    title_m = re.search(r'<title>\s*(.*?)\((\d{6})\)', page, re.S | re.I)
    name = html.unescape(title_m.group(1).strip()) if title_m else code
    return name, data


def clean_html_text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment or "")).split())


def extract_company_profile(code):
    """提取公司简介、主营业务、注册地址与办公地址。"""
    page = fetch(f"https://basic.10jqka.com.cn/{code}/company.html", "gb18030")
    def after_label(label, tag="span"):
        m = re.search(rf"{re.escape(label)}.*?<{tag}[^>]*>(.*?)</{tag}>", page, re.S | re.I)
        return clean_html_text(m.group(1)) if m else ""
    business = after_label("主营业务：")
    products = after_label("产品名称：")
    office_address = after_label("办公地址：")
    region = after_label("所属地域：")
    website = after_label("公司网址：")
    intro_m = re.search(r"公司简介：</strong>\s*<p[^>]*>(.*?)</p>", page, re.S | re.I)
    intro = clean_html_text(intro_m.group(1)) if intro_m else ""
    registered_address = ""
    try:
        prefix = "SH" if code.startswith(("60", "68")) else "SZ"
        survey = json.loads(fetch(COMPANY_SURVEY_API.format(market_code=prefix + code)))
        basic = (survey.get("jbzl") or [{}])[0]
        registered_address = clean_html_text(basic.get("REG_ADDRESS", ""))
        office_address = office_address or clean_html_text(basic.get("ADDRESS", ""))
        region = region or clean_html_text(basic.get("PROVINCE", ""))
        website = website or clean_html_text(basic.get("ORG_WEB", ""))
    except Exception:
        pass
    if not any((business, products, intro)):
        raise ValueError("未能从公开资料获取公司介绍")
    summary_parts = []
    if business: summary_parts.append(f"公司主营{business.rstrip('。')}。")
    if products: summary_parts.append(f"主要产品或业务类别包括：{products.rstrip('。')}。")
    if intro and intro not in business: summary_parts.append(intro)
    return {"business": business, "products": products, "introduction": intro,
            "registered_address": registered_address, "office_address": office_address,
            "region": region, "website": website, "summary": "".join(summary_parts),
            "source": f"https://basic.10jqka.com.cn/{code}/company.html"}


def extract_top_shareholders(code):
    """从同花顺股东研究页提取最新报告期十大股东。"""
    page = fetch(f"https://basic.10jqka.com.cn/{code}/holder.html", "gb18030")
    section = re.search(r'<div[^>]+id=["\']tenholder["\'][^>]*>([\s\S]*?)<div[^>]+id=["\']holder_pop_up["\']', page, re.I)
    scope = section.group(1) if section else page
    period_m = re.search(r'<a[^>]*class=["\'][^"\']*tdates[^"\']*["\'][^>]*>(\d{4}-\d{2}-\d{2})</a>', scope, re.I)
    table_m = re.search(r'<div[^>]+id=["\']ther_1["\'][^>]*>[\s\S]*?<table[^>]*>([\s\S]*?)</table>', scope, re.I)
    if not period_m or not table_m:
        raise ValueError("未能获取最新十大股东")
    table = table_m.group(1)
    caption_m = re.search(r'<caption[^>]*>([\s\S]*?)</caption>', table, re.I)
    summary = clean_html_text(caption_m.group(1)) if caption_m else ""
    holders = []
    tbody_m = re.search(r'<tbody[^>]*>([\s\S]*?)</tbody>', table, re.I)
    for row in re.findall(r'<tr[^>]*>([\s\S]*?)</tr>', tbody_m.group(1) if tbody_m else "", re.I):
        cells = re.findall(r'<(?:th|td)[^>]*>([\s\S]*?)</(?:th|td)>', row, re.I)
        values = [clean_html_text(c) for c in cells]
        if len(values) >= 5:
            change_ratio = values[4]
            share_type = values[5] if len(values) > 5 else ""
            if change_ratio.startswith("新进 ") and not share_type:
                change_ratio, share_type = "新进", change_ratio[3:].strip()
            elif change_ratio.startswith("新进 ") and share_type == "点击查看":
                change_ratio, share_type = "新进", change_ratio[3:].strip()
            holders.append({"name": values[0], "shares": values[1], "change": values[2],
                            "ratio": values[3], "change_ratio": change_ratio,
                            "share_type": share_type})
    return {"shareholder_period": period_m.group(1), "shareholder_summary": summary,
            "top_shareholders": holders[:10],
            "shareholder_source": f"https://basic.10jqka.com.cn/{code}/holder.html"}


def pct_text(value):
    return "未披露" if value is None else f"{value * 100:.2f}%"


def build_company_analysis(profile, financials):
    """结合最新报告期财务数据和主营业务，生成规则透明的现状与前景分析。"""
    periods = financials.get("years") or []
    metrics = financials.get("metrics") or {}
    index = len(periods) - 1
    def latest(key):
        values = metrics.get(key) or []
        return values[index] if 0 <= index < len(values) else None
    period = periods[index] if periods else "最新报告期"
    revenue, revenue_growth = latest("revenue"), latest("revenue_growth")
    profit, profit_growth = latest("net_profit"), latest("net_profit_growth")
    gross_margin, net_margin, roe = latest("gross_margin"), latest("net_margin"), latest("roe")
    debt_ratio, dividend_yield = latest("debt_ratio"), latest("dividend_yield")
    status_bits = []
    money_unit = metric_unit(financials, "revenue", "亿元")
    if revenue is not None: status_bits.append(f"营业总收入{revenue:.2f}{money_unit}，同比{pct_text(revenue_growth)}")
    if profit is not None: status_bits.append(f"归母净利润{profit:.2f}{money_unit}，同比{pct_text(profit_growth)}")
    if gross_margin is not None: status_bits.append(f"销售毛利率{pct_text(gross_margin)}")
    if net_margin is not None: status_bits.append(f"销售净利率{pct_text(net_margin)}")
    if roe is not None: status_bits.append(f"净资产收益率{pct_text(roe)}")
    if debt_ratio is not None: status_bits.append(f"资产负债率{pct_text(debt_ratio)}")
    if revenue_growth is not None and profit_growth is not None:
        if revenue_growth >= 0 and profit_growth >= 0:
            trend = "收入与利润保持同比增长，经营动能整体偏正。"
        elif revenue_growth < 0 and profit_growth < 0:
            trend = "收入与利润均同比下降，短期经营处于调整或承压阶段。"
        elif revenue_growth >= 0 > profit_growth:
            trend = "收入增长但利润下降，盈利能力和费用投入值得重点跟踪。"
        else:
            trend = "收入下降但利润改善，可能存在产品结构、成本或费用端优化。"
    else:
        trend = "部分同比指标暂未披露，需结合后续定期报告继续观察。"
    current_status = f"截至{period}，" + "；".join(status_bits) + "。" + trend

    text = " ".join((profile.get("business", ""), profile.get("products", ""), profile.get("introduction", "")))
    if any(k in text for k in ("白酒", "酒类", "酿酒")):
        drivers = ["核心品牌与产品结构升级能否持续提升吨价和盈利质量", "渠道库存、批价及终端动销能否改善", "全国化市场拓展与数字化渠道建设的成效", "消费需求和行业集中度变化对头部品牌的影响"]
        risks = ["白酒消费需求恢复不及预期", "渠道库存和价格体系波动", "行业竞争加剧及食品安全风险"]
    elif any(k in text for k in ("银行", "贷款", "存款")):
        drivers = ["净息差企稳与资产规模增长", "财富管理和中间业务收入提升", "资产质量及拨备覆盖水平改善"]
        risks = ["净息差继续收窄", "信用成本上升", "区域经济与房地产相关风险"]
    elif any(k in text for k in ("医药", "药品", "医疗", "生物")):
        drivers = ["核心产品放量与新品获批", "研发管线兑现和商业化效率", "渠道覆盖及海外市场拓展"]
        risks = ["研发和审批不确定性", "集采降价与医保控费", "产品竞争和合规风险"]
    elif any(k in text for k in ("半导体", "软件", "芯片", "信息技术", "电子")):
        drivers = ["行业需求复苏与国产替代进程", "研发投入向新产品和客户订单转化", "产品结构升级与规模效应释放"]
        risks = ["技术迭代和研发失败", "下游需求波动", "供应链与行业竞争风险"]
    else:
        drivers = ["核心产品或服务的需求增长", "产品结构、渠道和客户覆盖持续优化", "成本费用控制与经营现金流改善", "新业务投入能否形成可持续收入"]
        risks = ["行业需求波动", "竞争加剧导致价格或毛利率承压", "新项目执行和现金流回收不及预期"]
    if revenue_growth is not None and revenue_growth < 0:
        drivers.insert(0, "主营收入恢复及低基数后的增长拐点")
    if revenue_growth is not None and profit_growth is not None and profit_growth < revenue_growth:
        risks.insert(0, "利润增速弱于收入、盈利能力继续下滑")
    outlook = "未来发展取决于：" + "；".join(drivers) + "。"
    if dividend_yield is not None:
        outlook += f"按最新口径股息率约为{pct_text(dividend_yield)}，股东回报仍需结合盈利持续性和后续分红方案判断。"
    risk_text = "；".join(dict.fromkeys(risks)) + "。"
    return {"analysis_period": period, "current_status": current_status,
            "outlook": outlook, "risks": risk_text,
            "analysis_note": "以上为基于公开公司资料与最新财务指标的规则化分析，不代表盈利预测或投资建议。"}


def get_company_profile(code, force=False):
    code = normalize_code(code)
    if not code:
        raise ValueError("请输入有效的 A 股或港股代码")
    hk = code.endswith(".HK")
    cached = None
    with DB_LOCK, db_conn() as con:
        row = con.execute("SELECT payload,updated_at FROM company_profiles WHERE code=?", (code,)).fetchone()
        if row: cached = dict(row)
    cached_payload = json.loads(cached["payload"]) if cached else None
    if cached_payload and cached_payload.get("profile_version") == 3 and not force:
        result = cached_payload; result.update(from_cache=True, updated_at=cached["updated_at"]); return result
    try:
        if hk:
            result = hk_profile(code)
        else:
            result = extract_company_profile(code)
            result.update(extract_top_shareholders(code))
        financials = get_financials(code, False)
        result.update(build_company_analysis(result, financials))
        result["profile_version"] = 3
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        with DB_LOCK, db_conn() as con:
            con.execute("INSERT INTO company_profiles(code,payload,updated_at) VALUES(?,?,?) ON CONFLICT(code) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at", (code,json.dumps(result,ensure_ascii=False),now))
        result.update(from_cache=False, updated_at=now); return result
    except Exception:
        if cached:
            result=json.loads(cached["payload"]); result.update(from_cache=True,updated_at=cached["updated_at"],warning="联网刷新失败，已返回旧介绍"); return result
        raise


def report_label(report_date):
    year, month, day = report_date.split("-")
    suffix = {"03-31": "一季报", "06-30": "中报", "09-30": "三季报", "12-31": "年报"}.get(f"{month}-{day}", report_date)
    return f"{year}{suffix}"


def latest_quote(code):
    raw = fetch(LATEST_QUOTE_API.format(code=code))
    m = re.search(r"\((.*)\)\s*$", raw)
    data = json.loads(m.group(1)) if m else {}
    row = data.get(f"hs_{code}", {})
    price = float(row["11"]) if row.get("11") else None
    quote_time = row.get("1")
    return price, quote_time


def dynamic_pe(code):
    """读取同花顺实时估值中的动态市盈率原始值（字段2942）。"""
    raw = fetch(REALTIME_VALUATION_API.format(code=code))
    m = re.search(r"\((.*)\)\s*$", raw)
    data = json.loads(m.group(1)) if m else {}
    value = (data.get("items") or {}).get("2942")
    number = float(value) if value not in (None, "", "--") else None
    return number if number is None or math.isfinite(number) else None


def dividend_data(code, labels):
    """读取同花顺分红融资页；年报用原始税前分红率，最新期按现金分红/最新价计算。"""
    page = fetch(f"https://basic.10jqka.com.cn/{code}/bonus.html", "gb18030")
    rows = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)]
        if cells:
            rows[cells[0]] = cells
    yields = []
    try:
        latest_price, quote_time = latest_quote(code)
    except Exception:
        latest_price = quote_time = None
    for label in labels:
        cells = rows.get(label)
        if not cells:
            yields.append(None); continue
        if label.endswith("年报"):
            match = re.fullmatch(r"(-?\d+(?:\.\d+)?)%", cells[-1])
            yields.append(float(match.group(1)) / 100 if match else None)
        else:
            # 最新报告期股息率采用TTM口径：最新行情日前365天内已经实施的现金分红合计÷最新价。
            if not latest_price or not quote_time:
                yields.append(None); continue
            end_date = datetime.strptime(quote_time[:8], "%Y%m%d")
            start_date = end_date - timedelta(days=365)
            cash_per_share = 0.0
            for dividend_cells in rows.values():
                if len(dividend_cells) < 9 or dividend_cells[8] != "实施方案":
                    continue
                cash = re.search(r"10派\s*([\d.]+)元", dividend_cells[4])
                date_match = re.fullmatch(r"\d{4}-\d{2}-\d{2}", dividend_cells[6])
                if not cash or not date_match:
                    continue
                ex_date = datetime.strptime(dividend_cells[6], "%Y-%m-%d")
                if start_date < ex_date <= end_date:
                    cash_per_share += float(cash.group(1)) / 10
            yields.append(cash_per_share / latest_price)
    return yields, latest_price, quote_time


def historical_closes(code, report_dates):
    """按报告期匹配当日或之前最近交易日的不复权月末收盘价。"""
    prefix = "sh" if code.startswith(("60", "68")) else "sz"
    symbol = prefix + code
    raw = json.loads(fetch(HISTORICAL_PRICE_API.format(symbol=symbol)))
    rows = ((raw.get("data") or {}).get(symbol) or {}).get("month") or []
    observations = []
    for row in rows:
        try:
            observations.append((datetime.strptime(row[0], "%Y-%m-%d"), float(row[2])))
        except (ValueError, TypeError, IndexError):
            continue
    observations.sort(key=lambda x: x[0])
    values, actual_dates = [], []
    for report_date in report_dates:
        target = datetime.strptime(report_date, "%Y-%m-%d")
        eligible = [(d, v) for d, v in observations if d <= target]
        if eligible:
            d, v = eligible[-1]
            values.append(v if math.isfinite(v) else None)
            actual_dates.append(d.strftime("%Y-%m-%d"))
        else:
            values.append(None); actual_dates.append(None)
    return values, actual_dates


def total_return_metrics(code):
    """以后复权月线计算上市以来年化总收益率和历史累计总收益率。"""
    prefix = "sh" if code.startswith(("60", "68")) else "sz"
    symbol = prefix + code
    raw = json.loads(fetch(TOTAL_RETURN_API.format(symbol=symbol)))
    block = (raw.get("data") or {}).get(symbol) or {}
    rows = block.get("hfqmonth") or []
    if len(rows) < 2:
        return None, None, None, None
    first, last = rows[0], rows[-1]
    start, end = datetime.strptime(first[0], "%Y-%m-%d"), datetime.strptime(last[0], "%Y-%m-%d")
    start_price, end_price = float(first[2]), float(last[2])
    years = (end - start).days / 365.2425
    if years <= 0 or start_price <= 0 or end_price <= 0 or not all(map(math.isfinite, (years, start_price, end_price))):
        return None, None, first[0], last[0]
    cumulative = end_price / start_price - 1
    cagr = (end_price / start_price) ** (1 / years) - 1
    return (cagr if math.isfinite(cagr) else None), (cumulative if math.isfinite(cumulative) else None), first[0], last[0]


def a_share_forecast_inputs(financials, annual_profits):
    periods = financials.get("years") or []
    metrics = financials.get("metrics") or {}
    report_dates = financials.get("report_dates") or []
    prices = financials.get("report_prices") or []
    latest_profit = metrics.get("net_profit", [None] * len(periods))
    latest_profit_val = latest_profit[-1] if latest_profit and latest_profit[-1] is not None else annual_profits[-1]
    latest_report_date = report_dates[-1] if report_dates else ""
    if latest_report_date.endswith("12-31"):
        annualized_profit = latest_profit_val
    else:
        annual_profits_all = [metrics.get("net_profit", [None]*len(periods))[i] for i, d in enumerate(report_dates) if d and d.endswith("12-31")]
        annualized_profit = annual_profits_all[-1] if annual_profits_all else latest_profit_val
    shares = 14.72
    try:
        prefix = "SH" if (financials.get("code", "")).startswith(("60", "68")) else "SZ"
        survey = json.loads(fetch(COMPANY_SURVEY_API.format(market_code=prefix + financials.get("code", ""))))
        basic = (survey.get("jbzl") or [{}])[0]
        shares = float(basic.get("REG_CAPITAL", 147190.1463)) / 10000 or 14.72
    except Exception:
        pass
    pe_samples, unadj_prices = [], []
    try:
        prefix = "sh" if (financials.get("code", "")).startswith(("60", "68")) else "sz"
        symbol = prefix + financials.get("code", "")
        raw = json.loads(fetch(UNADJUSTED_PRICE_API.format(symbol=symbol)))
        rows = ((raw.get("data") or {}).get(symbol) or {}).get("month") or []
        observations = []
        for row in rows:
            try: observations.append((datetime.strptime(row[0], "%Y-%m-%d"), float(row[2])))
            except Exception: continue
        observations.sort(key=lambda x: x[0])
        for rd in report_dates:
            target = datetime.strptime(rd, "%Y-%m-%d")
            eligible = [(d, v) for d, v in observations if d <= target]
            unadj_prices.append(eligible[-1][1] if eligible and math.isfinite(eligible[-1][1]) else None)
        unadj_prices = (unadj_prices + [None] * len(prices))[:len(prices)]
    except Exception:
        unadj_prices = [None] * len(prices)
    for i in range(min(len(unadj_prices), len(latest_profit))):
        p, profit_i = unadj_prices[i], latest_profit[i]
        if p and profit_i and profit_i > 0:
            annualized_i = profit_i
            rd = report_dates[i] if i < len(report_dates) else ""
            if rd.endswith("06-30"): annualized_i = profit_i * 2
            elif rd.endswith("09-30"): annualized_i = profit_i * 4 / 3
            elif rd.endswith("03-31"): annualized_i = profit_i * 4
            if annualized_i > 0:
                pe_samples.append(p / (annualized_i / shares))
    return annualized_profit / shares, unadj_prices, pe_samples, shares


def build_price_forecast(financials, hk_eps=None, hk_pe_eps=None, hk_fx_now=None):
    """基于PE估值法预测未来5年股价区间。

    方法：
    1. 取近5个完整年度归母净利润，计算历史CAGR作为基准增速；
    2. 按年衰减因子模拟增速回归长期趋势；
    3. 用最新报告期年化净利润作为起点，逐年推算乐观/中性/悲观三档EPS；
    4. 用历史后复权PE分位数（中位数、25%分位、75%分位）作为估值锚；
    5. 预测股价 = EPS × PE分位值。
    """
    periods = financials.get("years") or []
    metrics = financials.get("metrics") or {}
    prices = financials.get("report_prices") or []
    dynamic_pe = financials.get("dynamic_pe")
    report_dates = financials.get("report_dates") or []
    annual_dates = financials.get("annual_dates")
    annual_indices = [i for i, d in enumerate(report_dates) if d and (d in annual_dates if annual_dates is not None else d.endswith("12-31"))][-5:]
    annual_profits = [metrics.get("net_profit", [None] * len(periods))[i] for i in annual_indices if i < len(metrics.get("net_profit", []))]
    annual_profits = [p for p in annual_profits if p is not None and p > 0]
    if len(annual_profits) < 2:
        return None
    base_cagr = (annual_profits[-1] / annual_profits[0]) ** (1 / (len(annual_profits) - 1)) - 1
    base_cagr = max(-0.3, min(0.5, base_cagr))

    latest_period = periods[-1] if periods else "最新"
    if hk_eps is not None:
        # Use issuer-disclosed EPS, not the A-share default share count.
        last_eps = hk_eps[annual_indices[-1]]
        if last_eps is None or last_eps <= 0 or not hk_fx_now:
            return None
        base_eps = last_eps * hk_fx_now
        unadj_prices = prices
        pe_samples = [prices[i] / hk_pe_eps[i] for i in annual_indices
                      if i < len(prices) and prices[i] and hk_pe_eps[i] and hk_pe_eps[i] > 0]
        shares = None
    else:
        base_eps, unadj_prices, pe_samples, shares = a_share_forecast_inputs(financials, annual_profits)
    pe_samples = [x for x in pe_samples if x and math.isfinite(x) and x > 0]
    if len(pe_samples) < 3:
        if dynamic_pe and math.isfinite(dynamic_pe):
            pe_samples = [dynamic_pe]
        else:
            return None
    pe_recent = pe_samples[-5:] if len(pe_samples) >= 5 else pe_samples
    pe_recent.sort()
    pe_median = pe_recent[len(pe_recent) // 2]
    pe_low = pe_recent[0]
    pe_high = pe_recent[-1]
    if pe_low == pe_median:
        pe_low = pe_median * 0.7
    if pe_high == pe_median:
        pe_high = pe_median * 1.3

    scenarios = {
        "optimistic": {"growth": max(base_cagr, base_cagr * 1.2 + 0.02), "pe": pe_high},
        "neutral": {"growth": base_cagr * 0.7, "pe": pe_median},
        "pessimistic": {"growth": min(base_cagr * 0.5, base_cagr - 0.05), "pe": pe_low},
    }
    current_year = int(latest_period[:4]) if latest_period[:4].isdigit() else datetime.now().year
    forecast_years = [str(current_year + i) for i in range(1, 6)]
    forecast = {"years": forecast_years, "scenarios": {}}
    base_year = int(report_dates[annual_indices[-1]][:4]) if hk_eps is not None else current_year
    for label, params in scenarios.items():
        eps_list, price_list = [], []
        eps = base_eps * (1 + params["growth"]) ** (current_year - base_year)
        for _ in forecast_years:
            eps *= 1 + params["growth"]
            eps_list.append(round(eps, 4))
            price_list.append(round(eps * params["pe"], 2))
        forecast["scenarios"][label] = {"eps": eps_list, "prices": price_list, "pe": round(params["pe"], 2), "growth": round(params["growth"] * 100, 2)}
    # 其余主流估值方法均使用中性EPS路径，以便不同模型可以横向比较。
    neutral_eps = forecast["scenarios"]["neutral"]["eps"]
    neutral_growth_pct = max(0.0, forecast["scenarios"]["neutral"]["growth"])

    # PEG：目标PEG取1.0，目标PE等于盈利增速百分数，并设置8-35倍的合理边界。
    peg_pe = max(8.0, min(35.0, neutral_growth_pct))
    peg_prices = [round(eps * peg_pe, 2) for eps in neutral_eps]

    # 股息率法：假设分红率60%，目标股息率取近5个完整年度股息率中位数，并限制在2%-8%。
    dividend_series = metrics.get("dividend_yield") or []
    annual_dividends = [dividend_series[i] for i in annual_indices if i < len(dividend_series) and dividend_series[i] is not None and dividend_series[i] > 0]
    target_yield = sorted(annual_dividends)[len(annual_dividends) // 2] if annual_dividends else 0.04
    target_yield = max(0.02, min(0.08, target_yield))
    payout_ratio = 0.60
    dividend_prices = [round(eps * payout_ratio / target_yield, 2) for eps in neutral_eps]

    # 简化DCF：以EPS作为股东自由现金流代理，折现率10%、永续增长率3%。
    discount_rate, terminal_growth = 0.10, 0.03
    dcf_multiple = (1 + terminal_growth) / (discount_rate - terminal_growth)
    dcf_prices = [round(eps * dcf_multiple, 2) for eps in neutral_eps]

    # 历史趋势法：按最近5年不复权价格CAGR外推，并将年增速限制在-25%至+25%。
    recent_prices = [p for p in (unadj_prices[-6:] if hk_eps is None else [unadj_prices[i] for i in annual_indices if i < len(unadj_prices)]) if p is not None and p > 0]
    latest_actual_price = ((financials.get("latest_price") or (recent_prices[-1] if recent_prices else None)) if hk_eps is not None
                           else (recent_prices[-1] if recent_prices else financials.get("latest_price"))) or 0
    if len(recent_prices) >= 2:
        history_years = max(1, len(recent_prices) - 1)
        price_cagr = (recent_prices[-1] / recent_prices[0]) ** (1 / history_years) - 1
    else:
        price_cagr = 0.0
    price_cagr = max(-0.25, min(0.25, price_cagr))
    trend_available = hk_eps is None or (len(recent_prices) >= 2 and latest_actual_price > 0)
    trend_prices = [round(latest_actual_price * (1 + price_cagr) ** i, 2) for i in range(1, 6)] if trend_available else [None] * 5

    methods = {
        "pe": {"name": "PE估值法", "prices": forecast["scenarios"]["neutral"]["prices"], "assumption": f"PE={pe_median:.2f}倍"},
        "peg": {"name": "PEG估值法", "prices": peg_prices, "assumption": f"PEG=1，目标PE={peg_pe:.2f}倍"},
        "dividend": {"name": "股息率法", "prices": dividend_prices, "assumption": f"分红率={payout_ratio*100:.0f}%，目标股息率={target_yield*100:.2f}%"},
        "dcf": {"name": "简化DCF法", "prices": dcf_prices, "assumption": f"折现率={discount_rate*100:.0f}%，永续增长率={terminal_growth*100:.0f}%"},
        "trend": {"name": "历史趋势法", "prices": trend_prices, "assumption": f"近5年不复权股价CAGR={price_cagr*100:.2f}%" if trend_available else "缺少可比历史行情，未计入综合区间"},
    }
    composite = []
    for i in range(5):
        vals = sorted(m["prices"][i] for m in methods.values() if m["prices"][i] is not None)
        composite.append({"low": round(vals[0], 2), "high": round(vals[-1], 2), "median": round(vals[len(vals)//2], 2)})
    forecast["methods"] = methods
    forecast["composite"] = composite
    forecast["latest_actual_price"] = round(latest_actual_price, 2) if latest_actual_price else None
    forecast["current_eps"] = round(base_eps, 4)
    forecast["pe_median"] = round(pe_median, 2)
    forecast["pe_low"] = round(pe_low, 2)
    forecast["pe_high"] = round(pe_high, 2)
    forecast["base_cagr"] = round(base_cagr * 100, 2)
    forecast["shares"] = round(shares, 2) if shares is not None else None
    forecast["method"] = "采用PE、PEG、目标股息率、简化DCF和历史趋势五种方法。PE/PEG/股息率/DCF共用中性EPS路径；历史趋势法按近5年不复权股价CAGR外推。"
    if hk_eps is not None:
        forecast["method"] += " 港股用公司披露的完整年度 EPS，按汇率折算为报价币种。"
    forecast["disclaimer"] = "模型基于历史数据和固定假设，仅用于情景推演，不构成盈利预测或投资建议；DCF以EPS近似股东自由现金流，结果对假设高度敏感。"
    return forecast


def supplementary_valuation_metrics(code, report_dates, prices, financials):
    """计算历史企业价值EV及最新报告期简化DCF每股价值。金额单位为亿元。"""
    raw = json.loads(fetch(THS_API.format(code=code, kind="debt")))
    debt_data = json.loads(raw.get("flashData") or "{}")
    dates = (debt_data.get("report") or [[]])[0]
    titles = [x[0] if isinstance(x, list) else x for x in (debt_data.get("title") or [])[1:]]
    rows = (debt_data.get("report") or [])[1:]
    table = {title: rows[i] for i, title in enumerate(titles) if i < len(rows)}
    def series(key):
        row = table.get(key, [])
        result = []
        for d in report_dates:
            try: result.append(parse_number(row[dates.index(d)]))
            except (ValueError, IndexError): result.append(None)
        return result
    cash = series("货币资金")
    short_debt = series("短期借款")
    long_debt = series("长期借款")
    bonds = series("应付债券")
    current_due = series("一年内到期的非流动负债")
    share_capital = series("实收资本（或股本）")
    ev = []
    for i, price in enumerate(prices):
        shares = share_capital[i] if i < len(share_capital) else None
        if price is None or shares is None:
            ev.append(None); continue
        debt = sum(x or 0 for x in (short_debt[i], long_debt[i], bonds[i], current_due[i]))
        ev.append(round(price * shares + debt - (cash[i] or 0), 2))

    # 简化DCF：以最新完整年报EPS为现金流代理，按中性增速预测5年并计算终值。
    forecast = financials.get("price_forecast") or {}
    base_eps = forecast.get("current_eps")
    neutral = ((forecast.get("scenarios") or {}).get("neutral") or {})
    growth = (neutral.get("growth") or 0) / 100
    discount_rate, terminal_growth = 0.10, 0.03
    dcf_value = None
    if base_eps is not None and discount_rate > terminal_growth:
        cashflow = base_eps
        pv = 0.0
        for year in range(1, 6):
            cashflow *= 1 + growth
            pv += cashflow / ((1 + discount_rate) ** year)
        terminal = cashflow * (1 + terminal_growth) / (discount_rate - terminal_growth)
        pv += terminal / ((1 + discount_rate) ** 5)
        dcf_value = round(pv, 2) if math.isfinite(pv) else None
    dcf_series = [None] * len(report_dates)
    if dcf_series: dcf_series[-1] = dcf_value
    return ev, dcf_series, {
        "ev": "报告期总市值 + 短期借款 + 长期借款 + 应付债券 + 一年内到期非流动负债 - 货币资金",
        "dcf_per_share": f"最新完整年报EPS为现金流代理，未来5年按中性增速{growth*100:.2f}%预测，折现率10%，永续增长率3%"
    }


def operational_forward_metrics(code, report_dates):
    """从三大报表计算前瞻经营质量指标，金额单位亿元。"""
    def load_kind(kind):
        outer = json.loads(fetch(THS_API.format(code=code, kind=kind)))
        return json.loads(outer.get("flashData") or "{}")
    datasets = {k: load_kind(k) for k in ("debt", "benefit", "cash")}
    def make_table(dataset):
        dates = (dataset.get("report") or [[]])[0]
        titles = [x[0] if isinstance(x, list) else x for x in (dataset.get("title") or [])[1:]]
        rows = (dataset.get("report") or [])[1:]
        return dates, {t: rows[i] for i, t in enumerate(titles) if i < len(rows)}
    tables = {k: make_table(v) for k, v in datasets.items()}
    def aligned(kind, key):
        dates, table = tables[kind]; row = table.get(key, [])
        out=[]
        for d in report_dates:
            try: out.append(parse_number(row[dates.index(d)]))
            except (ValueError, IndexError): out.append(None)
        return out
    def yoy_from_raw(kind, key):
        dates, table = tables[kind]; row = table.get(key, []); out=[]
        for d in report_dates:
            prev = str(int(d[:4])-1)+d[4:]
            try:
                cur, old = parse_number(row[dates.index(d)]), parse_number(row[dates.index(prev)])
                out.append((cur / old - 1) if cur is not None and old not in (None,0) else None)
            except (ValueError, IndexError): out.append(None)
        return out

    contract = aligned("debt", "合同负债")
    contract_growth = yoy_from_raw("debt", "合同负债")
    cash_balance = aligned("debt", "货币资金")
    assets = aligned("debt", "资产合计")
    equity = aligned("debt", "所有者权益（或股东权益）合计")
    short_debt = aligned("debt", "短期借款")
    long_debt = aligned("debt", "长期借款")
    bonds = aligned("debt", "应付债券")
    current_due = aligned("debt", "一年内到期的非流动负债")
    operating_profit = aligned("benefit", "三、营业利润")
    total_profit = aligned("benefit", "四、利润总额")
    income_tax = aligned("benefit", "减：所得税费用")
    interest_expense = aligned("benefit", "其中：利息费用")
    net_profit = aligned("benefit", "归属于母公司所有者的净利润")
    ocf = aligned("cash", "经营活动产生的现金流量净额")
    capex = aligned("cash", "购建固定资产、无形资产和其他长期资产支付的现金")

    result = {"contract_liability": contract, "contract_liability_growth": contract_growth,
              "capital_expenditure": capex}
    for key in ("ocf_to_profit", "free_cash_flow", "roic", "interest_debt_ratio", "interest_coverage"):
        result[key] = []
    for i in range(len(report_dates)):
        debt = sum(x or 0 for x in (short_debt[i], long_debt[i], bonds[i], current_due[i]))
        result["ocf_to_profit"].append((ocf[i] / net_profit[i]) if ocf[i] is not None and net_profit[i] not in (None,0) else None)
        result["free_cash_flow"].append(round(ocf[i] - capex[i], 2) if ocf[i] is not None and capex[i] is not None else None)
        tax_rate = (income_tax[i] / total_profit[i]) if income_tax[i] is not None and total_profit[i] not in (None,0) else 0.25
        tax_rate = max(0, min(0.5, tax_rate))
        invested = (equity[i] or 0) + debt - (cash_balance[i] or 0)
        nopat = operating_profit[i] * (1-tax_rate) if operating_profit[i] is not None else None
        result["roic"].append((nopat / invested) if nopat is not None and invested > 0 else None)
        result["interest_debt_ratio"].append((debt / assets[i]) if assets[i] not in (None,0) else None)
        ebit = (total_profit[i] + interest_expense[i]) if total_profit[i] is not None and interest_expense[i] is not None else None
        result["interest_coverage"].append((ebit / interest_expense[i]) if ebit is not None and interest_expense[i] not in (None,0) else None)
    notes = {
        "contract_liability": "资产负债表合同负债，单位亿元",
        "contract_liability_growth": "合同负债较上年同期增长率",
        "ocf_to_profit": "经营活动现金流量净额÷归母净利润",
        "free_cash_flow": "经营活动现金流量净额－购建长期资产支付的现金，单位亿元",
        "roic": "税后营业利润÷（股东权益＋有息负债－货币资金）",
        "capital_expenditure": "购建固定资产、无形资产和其他长期资产支付的现金，单位亿元",
        "interest_debt_ratio": "（短期借款＋长期借款＋应付债券＋一年内到期非流动负债）÷总资产",
        "interest_coverage": "（利润总额＋利息费用）÷利息费用"
    }
    return result, notes


def report_series(data):
    dates = data["report"][0]
    annual = [(d, i) for i, d in enumerate(dates) if re.fullmatch(r"\d{4}-12-31", str(d))]
    annual = sorted(annual)[-30:]
    latest_date = max((d for d in dates if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d))), default=None)
    selected = list(annual)
    if latest_date and (not annual or latest_date > annual[-1][0]):
        selected.append((latest_date, dates.index(latest_date)))
    if not selected:
        raise ValueError("暂无可用财务报告期")
    titles = [x[0] if isinstance(x, list) else x for x in data["title"][1:]]
    rows = data["report"][1:]
    mapped = {t: [parse_number(rows[n][i]) for _, i in selected] for n, t in enumerate(titles)}
    labels = [d[:4] if d.endswith("12-31") else report_label(d) for d, _ in selected]
    return labels, [d for d, _ in selected], mapped


def normalize_code(code):
    value = (code or "").strip().upper()
    if re.fullmatch(r"(?:00|30|60|68|83|87|92)\d{4}", value):
        return value
    match = re.fullmatch(r"(?:HK\.?)?(\d{1,5})(?:\.HK)?", value)
    if match and int(match.group(1)):
        return match.group(1).zfill(5) + ".HK"
    return None


def valid_code(code):
    return bool(code and normalize_code(code) == code)


HK_REPORT_APIS = (
    "https://datacenter.eastmoney.com/securities/api/data/v1/get",
    "https://datacenter.eastmoney.com/api/data/v1/get",
    "https://datacenter-web.eastmoney.com/api/data/v1/get",
)
HK_F10 = "https://emweb.securities.eastmoney.com/PC_HKF10/FinancialAnalysis/index?type=web&code="
HK_REPORTS = {
    "income": "RPT_HKF10_FN_INCOME", "balance": "RPT_HKF10_FN_BALANCE",
    "cash": "RPT_HKSK_FN_CASHFLOW", "equity": "RPT_HKF10_INFO_EQUITY",
    "dividend": "RPT_HKF10_MAIN_DIVBASIC", "profile": "RPT_HKF10_INFO_ORGPROFILE",
    "holders": "RPT_HKF10_EQUITYCHG_HOLDER",
}
HK_SOURCE_LABEL = "东方财富港股财报 / 腾讯行情"


def hk_fetch(url, params=None, encoding="utf-8"):
    if params:
        url += "?" + urllib.parse.urlencode(params, safe=",")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=10) as res:
        return res.read().decode(encoding, errors="replace")


def hk_rows(code, dataset, sort="", suffix="", max_pages=32, columns="ALL"):
    params = {"reportName": HK_REPORTS[dataset], "columns": columns,
              "filter": f'(SECUCODE="{code}"){suffix}', "source": "F10", "client": "PC",
              "pageSize": 500, "pageNumber": 1}
    if sort:
        params.update(sortColumns=sort, sortTypes=",".join(["-1"] + ["1"] * sort.count(",")))
    rows = []
    endpoint = 0
    for page in range(1, max_pages + 1):
        params["pageNumber"] = page
        for step in range(len(HK_REPORT_APIS)):
            target = (endpoint + step) % len(HK_REPORT_APIS)
            try:
                obj = json.loads(hk_fetch(HK_REPORT_APIS[target], params))
                endpoint = target
                break
            except (OSError, ValueError) as exc:
                if step == len(HK_REPORT_APIS) - 1:
                    raise ValueError(f"港股数据源暂时无法连接（{dataset}），请稍后重新拉取。") from exc
        result = obj.get("result") or {}
        if not obj.get("success") and not result and not any(x in str(obj.get("message")) for x in ("没有相关数据", "无相关数据")):
            raise ValueError(f"港股数据源暂不可用（{dataset}）")
        rows.extend(row for row in result.get("data") or [] if row.get("SECUCODE") == code)
        if page >= (result.get("pages") or 0):
            break
    return rows


def hk_date(value):
    val = str(value or "")[:10].replace("/", "-")
    try:
        return date.fromisoformat(val).isoformat()
    except ValueError:
        return ""


def hk_statements(rows, cumulative=False):
    by_date = {}
    for row in rows:
        day = hk_date(row.get("REPORT_DATE"))
        if not day:
            continue
        start = hk_date(row.get("START_DATE"))
        currency = str(row.get("CURRENCY_CODE") or "").upper()
        period = str(row.get("DATE_TYPE_CODE") or "")
        if cumulative:
            if not start:
                continue
            span = (date.fromisoformat(day) - date.fromisoformat(start)).days + 1
            # Exclude standalone Q2/Q3 readings when the cumulative period is absent.
            if not {"001": 350, "002": 160, "003": 70, "004": 245}.get(period, 350) <= span <= 380:
                continue
            fy_end = hk_date(row.get("ORIG_FISCAL_YEAR"))
            fiscal_md = str(row.get("FISCAL_YEAR") or "")
            if fiscal_md and re.fullmatch(r"\d{2}-\d{2}", fiscal_md):
                if "02-28" <= fiscal_md <= "02-29":
                    fiscal_md = "02-28"  # handled by the duration check, including leap years
                else:
                    year = int(day[:4]) + (day[5:] > fiscal_md)
                    try:
                        fiscal_start = date.fromisoformat(f"{year - 1}-{fiscal_md}") + timedelta(days=1)
                        if abs((date.fromisoformat(start) - fiscal_start).days) > 14:
                            continue
                    except ValueError:
                        pass
            if period == "001" and fy_end and abs((date.fromisoformat(fy_end) - date.fromisoformat(day)).days) > 14:
                continue
        entry = by_date.get(day)
        if entry is None or (start and entry["start"] and start < entry["start"]):
            entry = {"start": start, "period": period, "currency": currency, "items": {}, "rows": {}}
            by_date[day] = entry
        if entry["start"] != start or entry["period"] != period or entry["currency"] != currency:
            continue
        key = str(row.get("STD_ITEM_CODE") or "")
        value = _finite(row.get("AMOUNT"))
        if value is not None and key not in entry["items"]:
            entry["items"][key] = value
            entry["rows"][key] = row
    return by_date


def hk_series(values, day, max_age=None):
    days, nums = values
    i = bisect.bisect_right(days, day) - 1
    if i < 0 or (max_age is not None and (date.fromisoformat(day) - date.fromisoformat(days[i])).days > max_age):
        return None, None
    return nums[i], days[i]


def hk_series_from(pairs):
    return tuple(map(tuple, zip(*sorted(dict(pairs).items())))) if pairs else ((), ())


def hk_bars(code, adjusted=False):
    sym = "hk" + code[:5]
    path = "hkfqkline/get" if adjusted else "kline/kline"
    query = f"{sym},month,,,400" + (",hfq" if adjusted else "")
    obj = json.loads(hk_fetch("https://web.ifzq.gtimg.cn/appstock/app/" + path, {"param": query}))
    data = (obj.get("data") or {}).get(sym) or {} if obj.get("code") == 0 else {}
    rows = data.get("hfqmonth" if adjusted else "month") or []
    return hk_series_from([(hk_date(r[0]), float(r[2])) for r in rows
                           if len(r) > 2 and hk_date(r[0]) and (_finite(r[2]) or 0) > 0])


def hk_quote(code):
    raw = hk_fetch("https://qt.gtimg.cn/q=hk" + code[:5], encoding="gbk")
    match = re.search(r'="([^"]*)"', raw)
    bits = match.group(1).split("~") if match else []
    if len(bits) <= 75 or bits[2] != code[:5] or (_finite(bits[3]) or 0) <= 0:
        return {}
    price, pe = _finite(bits[3]), _finite(bits[57])
    return {"name": bits[1], "price": price, "pe": pe if pe and pe > 0 else None,
            "time": bits[30], "date": hk_date(bits[30]), "currency": bits[75]}


HK_FX_CACHE = {}
HK_FX_LOCK = threading.Lock()


def hk_fx_history(currencies, start):
    currencies = set(currencies) - {"EUR", ""}
    if not currencies:
        return {}
    try:
        with HK_FX_LOCK:
            if HK_FX_CACHE.get("day") != date.today():
                tree = ET.fromstring(hk_fetch("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml"))
                pairs = {}
                for node in tree.iter():
                    day = node.get("time")
                    if not day:
                        continue
                    for item in node:
                        c, value = item.get("currency"), _finite(item.get("rate"))
                        if c and value and value > 0:
                            pairs.setdefault(c, []).append((day, value))
                if not pairs:
                    raise ValueError("历史汇率数据为空")
                HK_FX_CACHE.update(day=date.today(), currencies={c: hk_series_from(v) for c, v in pairs.items()})
            return {c: series for c, series in HK_FX_CACHE["currencies"].items() if c in currencies}
    except Exception:
        pass
    url = "https://data-api.ecb.europa.eu/service/data/EXR/D." + "+".join(sorted(currencies)) + ".EUR.SP00.A"
    data = hk_fetch(url, {"startPeriod": start, "format": "csvdata", "detail": "dataonly"})
    result = {}
    for row in csv.DictReader(StringIO(data)):
        day, value = hk_date(row.get("TIME_PERIOD")), _finite(row.get("OBS_VALUE"))
        if day and value and value > 0:
            result.setdefault(row["CURRENCY"], []).append((day, value))
    return {c: hk_series_from(pairs) for c, pairs in result.items()}


def hk_spot_fx(source, target, day):
    if source == target and source:
        return 1.0
    if not re.fullmatch(r"[A-Z]{3}", source or "") or not re.fullmatch(r"[A-Z]{3}", target or "") or not day:
        return None
    pairs = (source + target, target + source)
    try:
        raw = hk_fetch("https://qt.gtimg.cn/q=" + ",".join("wh" + pair for pair in pairs), encoding="gbk")
        for pair, content in re.findall(r'v_wh([A-Z]{6})="([^"]*)"', raw):
            bits = content.split("~")
            if len(bits) < 6 or pair not in pairs:
                continue
            stamp = bits[5]
            rate = _finite(bits[3])
            dated = hk_date(f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}")
            if dated and rate and rate > 0 and abs((date.fromisoformat(day) - date.fromisoformat(dated)).days) <= 5:
                return rate if pair == pairs[0] else 1 / rate
    except Exception:
        pass
    return None


def hk_fx_rate(history, source, target, day):
    if source and source == target:
        return 1.0
    if not day:
        return None
    s = 1 if source == "EUR" else hk_series(history.get(source, ((), ())), day, 7)[0]
    t = 1 if target == "EUR" else hk_series(history.get(target, ((), ())), day, 7)[0]
    return t / s if s and t else None


def hk_cash_events(rows):
    events, seen = [], set()
    for row in rows:
        day = hk_date(row.get("DIVIDEND_DATE"))
        plan = str(row.get("PLAN_EXPLAIN") or "")
        if str(row.get("IS_BFP")) != "0" or not day or (day, plan) in seen:
            continue
        seen.add((day, plan))
        sign = re.search(r"(?:每股派|相当于)\s*(?:港元|港币|港幣|HKD)\s*([\d.]+)", plan)
        if not sign:
            sign = re.search(r"每股(?:现金股息|派息|派)\s*([\d.]+)\s*(?:港元|港币|港幣|HKD)", plan)
        if sign and (_finite(sign.group(1)) or 0) > 0:
            events.append((day, float(sign.group(1))))
        elif re.search(r"每股派|现金股息", plan) and not re.search(r"分派.{0,15}(?:股份|实物)", plan):
            events.append((day, None))  # unknown cash amount prevents fabricating a complete yield
    return events


def hk_yield(events, day, price, currency, history):
    if events is None or not day or not price or not currency:
        return None
    begin = (date.fromisoformat(day) - timedelta(days=365)).isoformat()
    total = 0.0
    for payment, cash in events:
        if begin < payment <= day:
            fx = hk_fx_rate(history, "HKD", currency, payment)
            if cash is None or fx is None:
                return None
            total += cash * fx
    return total / price


def hk_profile(code):
    suffix = f'(@REPORT_DATE=max(SECUCODE="{code}"))'
    with ThreadPoolExecutor(max_workers=2) as pool:
        org_job = pool.submit(hk_rows, code, "profile", max_pages=1)
        holder_job = pool.submit(hk_rows, code, "holders", "REPORT_DATE,HOLDER_NAME", suffix, 1)
        org = next(iter(org_job.result()), None)
        if not org:
            raise ValueError("暂无该港股的公司资料")
        try:
            holders = holder_job.result()
        except Exception:
            holders = []
    period = max((hk_date(row.get("REPORT_DATE")) for row in holders), default="")
    holders = sorted((r for r in holders if hk_date(r.get("REPORT_DATE")) == period and "股东" in str(r.get("EQUITY_TYPE"))),
                     key=lambda r: _finite(r.get("TOTAL_SHARES_RATIO")) or 0, reverse=True)
    output, seen = [], set()
    for row in holders:
        name = row.get("HOLDER_NAME")
        if not name or name in seen or len(output) >= 10:
            continue
        seen.add(name)
        shares, ratio, change = (_finite(row.get(k)) for k in ("TOTAL_SHARES", "TOTAL_SHARES_RATIO", "SHARES_CHG_RATIO"))
        output.append({"name": name, "shares": f"{shares:,.0f}" if shares is not None else "—",
                       "ratio": f"{ratio:.4f}%" if ratio is not None else "—", "change": "—",
                       "change_ratio": f"{change:+.2f}%" if change is not None else "—",
                       "share_type": row.get("SHARES_TYPE") or "—"})
    return {"summary": str(org.get("ORG_PROFILE") or "").strip(), "introduction": str(org.get("ORG_PROFILE") or "").strip(),
            "business": org.get("MAIN_BUSINESS") or "", "products": org.get("INDUSTRY_TYPE") or org.get("BELONG_INDUSTRY") or "",
            "registered_address": org.get("REG_ADDRESS"), "office_address": org.get("ADDRESS"),
            "region": org.get("REG_PLACE"), "website": org.get("ORG_WEB"), "source_label": "东方财富港股公司概况和股东披露",
            "top_shareholders": output, "shareholder_period": period or None,
            "shareholder_summary": f"港股按公开披露列出主要股东，共 {len(output)} 位；不是完整持有人名册，不足十位不补齐。"}


def build_hk_financials(code):
    columns = "SECUCODE,SECURITY_NAME_ABBR,REPORT_DATE,START_DATE,FISCAL_YEAR,ORIG_FISCAL_YEAR,DATE_TYPE_CODE,CURRENCY_CODE,STD_ITEM_CODE,ITEM_NAME,AMOUNT,YOY_RATIO,ORG_TYPE"
    with ThreadPoolExecutor(max_workers=8) as pool:
        income_job = pool.submit(hk_rows, code, "income", "REPORT_DATE,STD_ITEM_CODE", columns=columns)
        balance_job = pool.submit(hk_rows, code, "balance", "REPORT_DATE,STD_ITEM_CODE", columns=columns.replace("START_DATE,", ""))
        cash_job = pool.submit(hk_rows, code, "cash", "REPORT_DATE,STD_ITEM_CODE", columns=columns)
        eq_job = pool.submit(hk_rows, code, "equity", "CHANGE_DATE", max_pages=6)
        div_job = pool.submit(hk_rows, code, "dividend")
        raw_job, hfq_job = pool.submit(hk_bars, code), pool.submit(hk_bars, code, True)
        quote_job = pool.submit(hk_quote, code)
        income = hk_statements(income_job.result(), True)
        if not income or not any(v["items"] for v in income.values()):
            raise ValueError("没有找到可用的港股利润表；请核对股票代码。人民币双柜台可改搜同一公司的港币柜台。")
        failures = []
        def optional(job, default, name):
            try:
                return job.result()
            except Exception:
                failures.append(name)
                return default
        balance = hk_statements(optional(balance_job, [], "资产负债表"))
        cash = hk_statements(optional(cash_job, [], "现金流量表"), True)
        equity = optional(eq_job, [], "历史股本")
        events = optional(div_job, None, "分红")
        events = hk_cash_events(events) if events is not None else None
        bars = optional(raw_job, ((), ()), "不复权行情")
        adjusted = optional(hfq_job, ((), ()), "后复权行情")
        quote = optional(quote_job, {}, "最新报价")
    all_dates = sorted(d for d, r in income.items() if r["items"])
    yearly = [d for d in all_dates if income[d]["period"] == "001"][-30:]
    dates = yearly + ([all_dates[-1]] if all_dates[-1] not in yearly else [])
    latest, last = dates[-1], income[dates[-1]]
    info = next(iter(last["rows"].values()))
    financial_currency = last["currency"]
    price_currency = quote.get("currency") or ("HKD" if not code.startswith("8") else "")
    quote_day = quote.get("date") or (bars[0][-1] if bars[0] else None)
    current_price = quote.get("price") or (bars[1][-1] if bars[1] else None)
    try:
        fx = hk_fx_history({financial_currency, price_currency, "HKD", "CNY"},
                           (date.fromisoformat(dates[0]) - timedelta(days=10)).isoformat())
    except Exception:
        fx = {}
        failures.append("历史汇率")
    fx_now = hk_fx_rate(fx, financial_currency, price_currency, quote_day) or hk_spot_fx(financial_currency, price_currency, quote_day)
    fcf_cny_rate = hk_fx_rate(fx, financial_currency, "CNY", latest)
    all_shares = hk_series_from([(hk_date(r.get("CHANGE_DATE")), r) for r in reversed(equity) if hk_date(r.get("CHANGE_DATE"))])
    def ratio(n, d):
        return n / d if n is not None and d is not None and d > 0 else None
    def unit(n):
        return n / 100000000 if n is not None else None
    def get(row, *keys):
        return next((row[k] for k in keys if k in row), None)
    def yoy(row, keys):
        record = get(row["rows"], *keys) or {}
        value = _finite(record.get("YOY_RATIO"))
        return value / 100 if value is not None else None
    def contract_amount(entry, currency):
        if entry.get("currency") != currency:
            return None
        for key, source in entry["rows"].items():
            if source.get("ITEM_NAME") in ("合同负债", "合约负债"):
                return entry["items"].get(key)
        return None
    rev_keys = ("004001001", "001003999", "002003999", "003001001", "004001999")
    profit_keys = ("004025002", "001025002", "002025002", "003025002")
    report_prices, price_dates, labels, eps_hkd, actual_eps = [], [], [], [], []
    metrics = {}
    for day in dates:
        row = income[day]; p = row["items"]
        b_row, c_row = balance.get(day, {}), cash.get(day, {})
        b = b_row.get("items", {}) if b_row.get("currency") == row["currency"] else {}
        c = c_row.get("items", {}) if c_row.get("currency") == row["currency"] and c_row.get("start") == row["start"] else {}
        bank = str(next(iter(row["rows"].values())).get("ORG_TYPE")) in {"001", "002", "003"}
        rev, profit, gross = get(p, *rev_keys), get(p, *profit_keys), p.get("004007999")
        eps = get(p, "004027002", "001027002", "002027002", "003027002")
        assets, debt = get(b, "004009999", "001001999", "002001999", "003001999"), get(b, "004025999", "001002999", "002002999", "003002999")
        parent_equity = get(b, "004030999", "001009999", "002009999", "003009999")
        total_equity, cash_balance = b.get("004036999"), b.get("004002010")
        start = date.fromisoformat(row["start"])
        prev_date = (start - timedelta(days=1)).isoformat()
        before = balance.get(prev_date, {})
        prev_b = before.get("items", {}) if before.get("currency") == row["currency"] else {}
        previous_equity = get(prev_b, "004030999", "001009999", "002009999", "003009999")
        avg_eq = (parent_equity + previous_equity) / 2 if parent_equity is not None and previous_equity is not None else None
        recv, prev_recv = b.get("004002003"), prev_b.get("004002003")
        recv_days = ratio((recv + prev_recv) / 2 * ((date.fromisoformat(day) - start).days + 1), rev) if recv is not None and prev_recv is not None else None
        debt_parts = [b[k] for k in ("004011010", "004020001", "004020007", "004020018") if k in b and b[k] >= 0]
        interest_debt = sum(debt_parts) if debt_parts and not bank else None
        op_profit, tax, pretax, interest = (p.get(k) for k in ("004010999", "004012001", "004011999", "004011201"))
        tax_rate = ratio(tax, pretax)
        roic = ratio(op_profit * (1 - tax_rate), total_equity + interest_debt - cash_balance) if all(x is not None for x in (op_profit, tax_rate, total_equity, interest_debt, cash_balance)) and 0 <= tax_rate <= 1 else None
        # Do not equate generic deferred income with contract liabilities.
        contracts = contract_amount(b_row, row["currency"])
        prior_annual_day = str(int(day[:4]) - 1) + day[4:]
        contracts_base = contract_amount(balance.get(prior_annual_day, {}), row["currency"])
        contracts_yoy = ratio(contracts, contracts_base)
        capex = sum(abs(c[k]) for k in ("005005", "005007") if k in c) if "005005" in c or "005007" in c else None
        ocf = c.get("003999")
        shares, _ = hk_series(all_shares, day)
        shares = shares or {}
        total_shares, hk_shares = _finite(shares.get("TOTAL_SHARES")), _finite(shares.get("HK_SHARES"))
        price, price_date = hk_series(bars, day, 40)
        price_in_books = hk_fx_rate(fx, price_currency, row["currency"], price_date)
        eps_rate = hk_fx_rate(fx, row["currency"], price_currency, price_date)
        ev = (price * total_shares * price_in_books + interest_debt - cash_balance
              if not bank and price and total_shares and total_shares == hk_shares and price_in_books
              and interest_debt is not None and cash_balance is not None else None)
        amount_ok = bool(financial_currency and row["currency"] == financial_currency)
        item = {"revenue": unit(rev) if amount_ok else None, "revenue_growth": yoy(row, rev_keys),
                "net_profit": unit(profit) if amount_ok else None, "net_profit_growth": yoy(row, profit_keys), "deducted_profit": None,
                "gross_margin": ratio(gross, rev), "net_margin": ratio(profit, rev), "roe": ratio(profit, avg_eq),
                "operating_cash_flow": ratio(ocf, total_shares) if amount_ok else None, "receivable_days": recv_days,
                "contract_liability": unit(contracts) if amount_ok else None,
                "contract_liability_growth": contracts_yoy - 1 if contracts_yoy is not None else None, "ocf_to_profit": ratio(ocf, profit),
                "free_cash_flow": unit(ocf - capex) if amount_ok and ocf is not None and capex is not None else None,
                "roic": roic, "capital_expenditure": unit(capex) if amount_ok else None,
                "interest_debt_ratio": ratio(interest_debt, assets),
                "interest_coverage": ratio(pretax + abs(interest), abs(interest)) if pretax is not None and interest is not None and not bank else None,
                "debt_ratio": ratio(debt, assets), "enterprise_value": unit(ev) if amount_ok else None,
                "dcf_per_share": None, "dividend_yield": hk_yield(events, quote_day, current_price, price_currency, fx) if day == latest else hk_yield(events, price_date, price, price_currency, fx)}
        for key, value in item.items():
            metrics.setdefault(key, []).append(value)
        labels.append(day[:4] if day in yearly else day + {"002": " 中报", "003": " 一季报", "004": " 三季报"}.get(row["period"], ""))
        report_prices.append(price); price_dates.append(price_date)
        eps_hkd.append(eps * eps_rate if eps is not None and eps_rate else None)
        actual_eps.append(eps if amount_ok else None)
    return_period, total_return, cagr = [None, None], None, None
    if len(adjusted[0]) > 1:
        first, end = adjusted[0][0], adjusted[0][-1]
        years = (date.fromisoformat(end) - date.fromisoformat(first)).days / 365.2425
        if years > 0:
            multiple = adjusted[1][-1] / adjusted[1][0]
            return_period, total_return, cagr = [first, end], multiple - 1, multiple ** (1 / years) - 1
    payload = {"schema_version": 1, "market": "港股", "code": code, "name": info.get("SECURITY_NAME_ABBR") or quote.get("name") or code,
               "years": labels, "report_dates": dates, "annual_dates": yearly, "metrics": metrics,
               "financial_currency": financial_currency, "price_currency": price_currency, "fx_fcf_cny": fcf_cny_rate,
               "report_prices": report_prices, "price_dates": price_dates, "latest_price": current_price,
               "quote_time": quote.get("time") or quote_day, "dynamic_pe": quote.get("pe"),
               "total_return_cagr": cagr, "historical_total_return": total_return, "total_return_period": return_period,
               "source": HK_F10 + "HK." + code[:5], "source_label": HK_SOURCE_LABEL}
    notes = {"operating_cash_flow": "经营现金流÷报告期末总股本。",
             "dividend_yield": "过去365天按派息日统计已实施现金分红，除以同期不复权收盘价；实物分派不计入。",
             "dynamic_pe": "腾讯行情市盈率（TTM），不是 A 股看板同花顺的年化动态市盈率。",
             "capital_expenditure": "取港股现金流量表中可识别的固定资产及无形资产购建现金支出；未披露则留空。",
             "interest_debt_ratio": "按港股报表中可识别的短期贷款、长期贷款、债券及融资性票据计算，银行等不适用留空。",
             "enterprise_value": "按港股不复权股价及历史股本估算，按价格日期汇率折回财报币种；股本可能包含库存股。A/H 等多市场股本不能单用港股价计算，暂留空。",
             "total_return_cagr": "腾讯港股后复权月线计算，按行情覆盖起点至最新点，不保证覆盖上市首日。",
             "roic": "税后营业利润÷（总权益＋可识别有息负债－现金等价物）。"}
    payload["metric_notes"] = notes
    forecast = build_price_forecast(payload, hk_eps=actual_eps, hk_pe_eps=eps_hkd, hk_fx_now=fx_now)
    if forecast:
        payload["price_forecast"] = forecast
        neutral_growth = forecast["scenarios"]["neutral"]["growth"] / 100
        cashflows = [forecast["current_eps"] * (1 + neutral_growth) ** i for i in range(1, 6)]
        metrics["dcf_per_share"][-1] = round(sum(v / 1.1 ** i for i, v in enumerate(cashflows, 1)) + cashflows[-1] * 1.03 / .07 / 1.1 ** 5, 2)
    if failures:
        payload["warning"] = "港股部分数据源暂不可用：" + "、".join(failures) + "；缺失项留空。"
    return payload


def get_financials(code, force=False):
    code = normalize_code(code)
    if not code:
        raise ValueError("请输入有效的 A 股或港股代码")
    hk = code.endswith(".HK")
    if hk and code.startswith("8"):
        raise ValueError("当前支持港币等常规交易柜台；人民币双柜台请搜索同一公司的港币代码。")
    cached = None
    with DB_LOCK, db_conn() as con:
        row = con.execute("SELECT * FROM stocks WHERE code=?", (code,)).fetchone()
        if row:
            cached = dict(row)
    cached_payload = json.loads(cached["payload"]) if cached else None
    cache_current = cached_payload and cached_payload.get("schema_version") == (1 if hk else 14)
    if cache_current and not force and not (hk and cached_payload.get("warning")):
        payload = cached_payload
        payload.update(from_cache=True, updated_at=cached["updated_at"])
    elif hk:
        try:
            payload = build_hk_financials(code)
            if payload.get("warning") and cache_current and not cached_payload.get("warning"):
                raise ValueError(payload["warning"])
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            with DB_LOCK, db_conn() as con:
                con.execute("INSERT INTO stocks(code,name,payload,updated_at) VALUES(?,?,?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name,payload=excluded.payload,updated_at=excluded.updated_at",
                            (code, payload["name"], json.dumps(payload, ensure_ascii=False, allow_nan=False), now))
            payload.update(from_cache=False, updated_at=now)
        except Exception:
            if not cached_payload:
                raise
            payload = cached_payload
            payload.update(from_cache=True, updated_at=cached["updated_at"], warning="港股刷新未完整成功，已保留上次缓存。")
    else:
        try:
            name, data = extract_main(code)
            periods, report_dates, m = report_series(data)
            keys = {
                "revenue": "营业总收入", "revenue_growth": "营业总收入同比增长率",
                "net_profit": "净利润", "net_profit_growth": "净利润同比增长率", "deducted_profit": "扣非净利润",
                "gross_margin": "销售毛利率", "net_margin": "销售净利率", "roe": "净资产收益率",
                "operating_cash_flow": "每股经营现金流", "receivable_days": "应收账款周转天数", "debt_ratio": "资产负债率"
            }
            metrics = {k: m.get(v, [None] * len(periods)) for k, v in keys.items()}
            old_payload = json.loads(cached["payload"]) if cached else {}
            latest_price = quote_time = None
            try:
                dividend_labels = [f"{d[:4]}年报" if d.endswith("12-31") else report_label(d) for d in report_dates]
                metrics["dividend_yield"], latest_price, quote_time = dividend_data(code, dividend_labels)
            except Exception:
                old = old_payload.get("metrics", {}).get("dividend_yield", [])
                metrics["dividend_yield"] = (old + [None] * len(periods))[:len(periods)]
            try:
                cagr, cumulative_return, cagr_start, cagr_end = total_return_metrics(code)
            except Exception:
                cagr = old_payload.get("total_return_cagr")
                cumulative_return = old_payload.get("historical_total_return")
                cagr_start, cagr_end = (old_payload.get("total_return_period") or [None, None])[:2]
            try:
                latest_dynamic_pe = dynamic_pe(code)
            except Exception:
                latest_dynamic_pe = old_payload.get("dynamic_pe")
            try:
                report_prices, price_dates = historical_closes(code, report_dates)
            except Exception:
                report_prices = old_payload.get("report_prices", [None] * len(periods))
                price_dates = old_payload.get("price_dates", [None] * len(periods))
            # 独立行情接口单项失败时沿用已有缓存，不清空有效历史数据。
            interim_payload = {"schema_version": 14, "code": code, "name": name, "years": periods, "report_dates": report_dates, "metrics": metrics,
                       "report_prices": report_prices, "price_dates": price_dates,
                       "latest_price": latest_price, "quote_time": quote_time, "dynamic_pe": latest_dynamic_pe,
                       "total_return_cagr": cagr, "historical_total_return": cumulative_return, "total_return_period": [cagr_start, cagr_end],
                       "metric_notes": {"operating_cash_flow": "每股经营现金流（元/股）；中报/季报为年初至报告期末累计值",
                                        "dividend_yield": "完整年度沿用同花顺税前分红率；最新报告期按最新交易日前365天内已实施现金分红合计÷同花顺最新收盘价计算",
                                        "total_return_cagr": "后复权月线首末收盘价计算，近似反映现金分红与送转再投资后的上市以来年化总回报",
                                        "dynamic_pe": "同花顺实时估值原始字段2942；总市值÷按最新报告期推算的全年净利润"},
                       "source": THS_PAGE.format(code=code)}
            try:
                forecast = build_price_forecast(interim_payload)
                if forecast: interim_payload["price_forecast"] = forecast
            except Exception:
                pass
            try:
                ev_series, dcf_series, valuation_notes = supplementary_valuation_metrics(code, report_dates, report_prices, interim_payload)
                metrics["enterprise_value"] = ev_series
                metrics["dcf_per_share"] = dcf_series
                interim_payload["metric_notes"].update(valuation_notes)
            except Exception:
                metrics["enterprise_value"] = old_payload.get("metrics", {}).get("enterprise_value", [None] * len(periods))
                metrics["dcf_per_share"] = old_payload.get("metrics", {}).get("dcf_per_share", [None] * len(periods))
            try:
                forward_metrics, forward_notes = operational_forward_metrics(code, report_dates)
                metrics.update(forward_metrics)
                interim_payload["metric_notes"].update(forward_notes)
            except Exception:
                for key in ("contract_liability", "contract_liability_growth", "ocf_to_profit", "free_cash_flow", "roic", "capital_expenditure", "interest_debt_ratio", "interest_coverage"):
                    metrics[key] = old_payload.get("metrics", {}).get(key, [None] * len(periods))
            payload = interim_payload
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            with DB_LOCK, db_conn() as con:
                con.execute("INSERT INTO stocks(code,name,payload,updated_at) VALUES(?,?,?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name,payload=excluded.payload,updated_at=excluded.updated_at", (code, name, json.dumps(payload, ensure_ascii=False), now))
            payload.update(from_cache=False, updated_at=now)
        except Exception:
            if not cached:
                raise
            payload = json.loads(cached["payload"])
            payload.update(from_cache=True, updated_at=cached["updated_at"], warning="网络刷新失败，已返回旧缓存")
    with DB_LOCK, db_conn() as con:
        payload["is_favorite"] = bool(con.execute("SELECT 1 FROM favorites WHERE code=?", (code,)).fetchone())
    return payload


CURRENCY_LABELS = {"CNY": "人民币", "HKD": "港元", "USD": "美元", "EUR": "欧元", "SGD": "新元", "GBP": "英镑", "JPY": "日元", "AUD": "澳元"}


def currency_label(code):
    return CURRENCY_LABELS.get(code, code or "币种未披露")


def metric_unit(data, key, unit):
    if data.get("market") != "港股":
        return unit
    currency = data.get("price_currency") if key == "dcf_per_share" else data.get("financial_currency")
    if unit == "亿元":
        return "亿" + currency_label(currency)
    if unit == "元/股":
        return currency_label(currency) + "/股"
    return unit


def generate_excel_export(code):
    """生成当前股票完整Excel工作簿，返回(xlsx字节, 文件名)。"""
    from openpyxl import Workbook
    from openpyxl.chart import LineChart, Reference
    from openpyxl.chart.axis import ChartLines
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    data = get_financials(code, False)
    try:
        profile = get_company_profile(code, False)
    except Exception:
        profile = {}
    wb = Workbook()
    wb.remove(wb.active)
    bg, panel, panel2, line = "07111F", "0E1B2D", "13243B", "263A55"
    text, muted, cyan, amber, green, red, purple = "EDF4FF", "8FA5C2", "64DFDF", "FFC857", "65D6A6", "FF7A90", "B794F4"
    thin = Side(style="thin", color=line)

    def setup(ws, title, subtitle=""):
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.sheet_properties.outlinePr.summaryBelow = True
        ws.freeze_panes = "A5"
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=12)
        ws["A1"] = title
        ws["A1"].font = Font(name="Arial", size=18, bold=True, color=text)
        ws["A1"].fill = PatternFill("solid", fgColor=bg)
        ws["A1"].alignment = Alignment(vertical="center")
        ws.row_dimensions[1].height = 30
        if subtitle:
            ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=12)
            ws["A2"] = subtitle
            ws["A2"].font = Font(name="Arial", size=10, color=muted)
            ws["A2"].fill = PatternFill("solid", fgColor=bg)
        for row in ws.iter_rows(min_row=1, max_row=max(2, ws.max_row), min_col=1, max_col=12):
            for c in row:
                c.font = Font(name="Arial", size=c.font.sz or 10, bold=c.font.bold, color=c.font.color)
        ws.sheet_properties.tabColor = cyan

    def header(cell):
        cell.font = Font(name="Arial", bold=True, color=text)
        cell.fill = PatternFill("solid", fgColor=panel2)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=thin)

    def value_style(cell, pct=False):
        cell.font = Font(name="Arial", color=text)
        cell.fill = PatternFill("solid", fgColor=panel)
        cell.border = Border(bottom=thin)
        cell.alignment = Alignment(horizontal="right", vertical="center")
        if pct: cell.number_format = "0.00%;(0.00%);-"
        elif isinstance(cell.value, (int, float)): cell.number_format = "#,##0.00;(#,##0.00);-"

    periods = data.get("years", [])
    metrics = data.get("metrics", {})
    hk = data.get("market") == "港股"
    price_unit = currency_label(data.get("price_currency")) if hk else "元"
    money_unit = metric_unit(data, "revenue", "亿元")
    pe_label = "市盈率（TTM）" if hk else "动态市盈率"
    metric_defs = [
        ("revenue", "营业总收入", "亿元", False), ("revenue_growth", "营业收入增速", "%", True),
        ("net_profit", "归母净利润", "亿元", False), ("net_profit_growth", "净利润增速", "%", True),
        ("deducted_profit", "扣非净利润", "亿元", False), ("gross_margin", "销售毛利率", "%", True),
        ("net_margin", "销售净利率", "%", True), ("roe", "净资产收益率", "%", True),
        ("operating_cash_flow", "每股经营现金流", "元/股", False), ("receivable_days", "应收账款回款天数", "天", False),
        ("contract_liability", "合同负债", "亿元", False), ("contract_liability_growth", "合同负债增速", "%", True),
        ("ocf_to_profit", "经营现金流/净利润", "%", True), ("free_cash_flow", "自由现金流", "亿元", False),
        ("roic", "ROIC", "%", True), ("capital_expenditure", "资本开支", "亿元", False),
        ("interest_debt_ratio", "有息负债率", "%", True), ("interest_coverage", "利息保障倍数", "倍", False),
        ("enterprise_value", "企业价值EV", "亿元", False), ("dcf_per_share", "未来现金流折现", "元/股", False), ("debt_ratio", "资产负债率", "%", True),
        ("dividend_yield", "股息率（最新期TTM）", "%", True),
    ]
    metric_defs = [(k, name, metric_unit(data, k, u), pct) for k, name, u, pct in metric_defs]

    # 仪表盘
    ws = wb.create_sheet("仪表盘")
    source_label = data.get("source_label") or "同花顺F10及公开行情"
    bases = f"｜财报：{currency_label(data.get('financial_currency'))}｜股价：{price_unit}" if hk else ""
    setup(ws, f"{data.get('name', code)}（{code}）财务仪表盘", f"导出时间：{datetime.now():%Y-%m-%d %H:%M}｜数据来源：{source_label}{bases}")
    latest = len(periods) - 1
    cards = [
        ("营业总收入", metrics.get("revenue", [None])[-1], money_unit, False),
        ("营业收入增速", metrics.get("revenue_growth", [None])[-1], "%", True),
        ("归母净利润", metrics.get("net_profit", [None])[-1], money_unit, False),
        ("净利润增速", metrics.get("net_profit_growth", [None])[-1], "%", True),
        ("销售毛利率", metrics.get("gross_margin", [None])[-1], "%", True),
        ("净资产收益率", metrics.get("roe", [None])[-1], "%", True),
        ("股息率TTM", metrics.get("dividend_yield", [None])[-1], "%", True),
        (pe_label, data.get("dynamic_pe"), "倍", False),
        ("复合年化总收益率", data.get("total_return_cagr"), "%", True),
        ("历史累计总收益率", data.get("historical_total_return"), "%", True),
    ]
    for i, (label, val, unit, is_pct) in enumerate(cards):
        col = 1 + (i % 5) * 2; row = 4 + (i // 5) * 4
        ws.merge_cells(start_row=row, start_column=col, end_row=row, end_column=col+1)
        ws.merge_cells(start_row=row+1, start_column=col, end_row=row+1, end_column=col+1)
        ws.merge_cells(start_row=row+2, start_column=col, end_row=row+2, end_column=col+1)
        ws.cell(row, col, label); ws.cell(row, col).font = Font(name="Arial", size=10, color=muted)
        ws.cell(row, col).fill = PatternFill("solid", fgColor=panel)
        ws.cell(row, col).alignment = Alignment(horizontal="center")
        c = ws.cell(row+1, col, val)
        c.font = Font(name="Arial", size=17, bold=True, color=text); c.fill = PatternFill("solid", fgColor=panel)
        c.alignment = Alignment(horizontal="center", vertical="center")
        if is_pct: c.number_format = "0.00%"
        elif isinstance(val, (int,float)): c.number_format = "#,##0.00"
        ws.cell(row+2, col).fill = PatternFill("solid", fgColor=panel)
        ws.cell(row+2, col, f"{periods[latest] if latest >= 0 else '最新'} · {unit}")
        ws.cell(row+2, col).font = Font(name="Arial", size=9, color=muted)
        ws.cell(row+2, col).alignment = Alignment(horizontal="center")
    for c in range(1, 11): ws.column_dimensions[get_column_letter(c)].width = 15
    # 仪表盘趋势数据与主图
    start = 13
    ws.cell(start, 1, "报告期"); ws.cell(start, 2, "营业总收入"); ws.cell(start, 3, "归母净利润"); ws.cell(start, 4, "不复权收盘价")
    for c in range(1,5): header(ws.cell(start,c))
    for i,p in enumerate(periods, start+1):
        ws.cell(i,1,p); ws.cell(i,2,(metrics.get("revenue") or [None]*len(periods))[i-start-1]); ws.cell(i,3,(metrics.get("net_profit") or [None]*len(periods))[i-start-1]); ws.cell(i,4,(data.get("report_prices") or [None]*len(periods))[i-start-1])
        for c in range(1,5): value_style(ws.cell(i,c))
    chart = LineChart(); chart.title = "营业收入、归母净利润与不复权股价趋势"; chart.y_axis.title = f"财务指标（{money_unit}）"; chart.x_axis.title = "报告期"; chart.height=9; chart.width=22
    chart.add_data(Reference(ws,min_col=2,max_col=3,min_row=start,max_row=start+len(periods)),titles_from_data=True)
    chart.set_categories(Reference(ws,min_col=1,min_row=start+1,max_row=start+len(periods)))
    chart2 = LineChart(); chart2.y_axis.axId=200; chart2.y_axis.title=f"股价（{price_unit}）"; chart2.y_axis.crosses="max"; chart2.add_data(Reference(ws,min_col=4,min_row=start,max_row=start+len(periods)),titles_from_data=True)
    chart += chart2; ws.add_chart(chart,"F13")

    # 财务明细
    ws = wb.create_sheet("财务明细"); setup(ws, f"{data.get('name',code)} 财务指标明细", "最近30个完整年度 + 最新报告期")
    heads = ["报告期"] + [x[1] + (f"（{x[2]}）" if x[2] else "") for x in metric_defs] + [f"不复权收盘价（{price_unit}）","价格日期"]
    for j,h in enumerate(heads,1): ws.cell(4,j,h); header(ws.cell(4,j)); ws.column_dimensions[get_column_letter(j)].width = 16 if j>1 else 14
    for i,p in enumerate(periods,5):
        ws.cell(i,1,p); value_style(ws.cell(i,1))
        for j,(key,_,_,pct) in enumerate(metric_defs,2): ws.cell(i,j,(metrics.get(key) or [None]*len(periods))[i-5]); value_style(ws.cell(i,j),pct)
        j=len(metric_defs)+2; ws.cell(i,j,(data.get("report_prices") or [None]*len(periods))[i-5]); value_style(ws.cell(i,j)); ws.cell(i,j+1,(data.get("price_dates") or [None]*len(periods))[i-5]); value_style(ws.cell(i,j+1))
    ws.auto_filter.ref=f"A4:{get_column_letter(len(heads))}{4+len(periods)}"; ws.freeze_panes="B5"

    # 全部趋势图
    ws = wb.create_sheet("全部趋势图"); setup(ws, f"{data.get('name',code)} 全部指标趋势", "青色：财务指标｜黄色：不复权收盘价")
    row=4
    for idx,(key,label,unit,pct) in enumerate(metric_defs):
        ws.cell(row,1,"报告期"); ws.cell(row,2,label); ws.cell(row,3,"不复权收盘价")
        for c in range(1,4): header(ws.cell(row,c))
        for i,p in enumerate(periods,row+1):
            ws.cell(i,1,p); ws.cell(i,2,(metrics.get(key) or [None]*len(periods))[i-row-1]); ws.cell(i,3,(data.get("report_prices") or [None]*len(periods))[i-row-1])
            value_style(ws.cell(i,1)); value_style(ws.cell(i,2),pct); value_style(ws.cell(i,3))
        ch=LineChart(); ch.title=f"{label} 与股价"; ch.y_axis.title=f"{label}（{unit}）"; ch.height=7; ch.width=17; ch.add_data(Reference(ws,min_col=2,min_row=row,max_row=row+len(periods)),titles_from_data=True); ch.set_categories(Reference(ws,min_col=1,min_row=row+1,max_row=row+len(periods)))
        ch2=LineChart(); ch2.y_axis.axId=200+idx; ch2.y_axis.title=f"不复权股价（{price_unit}）"; ch2.y_axis.crosses="max"; ch2.add_data(Reference(ws,min_col=3,min_row=row,max_row=row+len(periods)),titles_from_data=True); ch+=ch2
        anchor_col=5+(idx%2)*9; anchor_row=4+(idx//2)*16; ws.add_chart(ch,f"{get_column_letter(anchor_col)}{anchor_row}")
        row += len(periods)+3
    for c,w in {"A":14,"B":18,"C":18}.items(): ws.column_dimensions[c].width=w

    # 股价预测
    ws = wb.create_sheet("股价预测"); setup(ws, f"{data.get('name',code)} 未来5年股价预测", f"PE、PEG、股息率、DCF、历史趋势五种方法｜不复权股价（{price_unit}）")
    fc=data.get("price_forecast") or {}; years=fc.get("years") or []; methods=fc.get("methods") or {}; keys=["pe","peg","dividend","dcf","trend"]
    heads=["年度"]+[methods.get(k,{}).get("name",k) for k in keys]+["综合低值","综合高值","综合中位"]
    for j,h in enumerate(heads,1): ws.cell(4,j,h); header(ws.cell(4,j)); ws.column_dimensions[get_column_letter(j)].width=18
    for i,yr in enumerate(years,5):
        ws.cell(i,1,yr); value_style(ws.cell(i,1))
        for j,k in enumerate(keys,2): ws.cell(i,j,((methods.get(k) or {}).get("prices") or [None]*len(years))[i-5]); value_style(ws.cell(i,j))
        comp=(fc.get("composite") or [{}]*len(years))[i-5]; ws.cell(i,7,comp.get("low")); ws.cell(i,8,comp.get("high")); ws.cell(i,9,comp.get("median")); [value_style(ws.cell(i,c)) for c in range(7,10)]
    if years:
        ch=LineChart(); ch.title="五种方法股价预测"; ch.y_axis.title=f"预测股价（{price_unit}）"; ch.height=10; ch.width=22; ch.add_data(Reference(ws,min_col=2,max_col=6,min_row=4,max_row=4+len(years)),titles_from_data=True); ch.set_categories(Reference(ws,min_col=1,min_row=5,max_row=4+len(years))); ws.add_chart(ch,"A12")
    r=6+len(years); ws.cell(r,1,"预测方法与假设"); header(ws.cell(r,1)); ws.merge_cells(start_row=r,start_column=1,end_row=r,end_column=9)
    for k in keys:
        r+=1; ws.merge_cells(start_row=r,start_column=1,end_row=r,end_column=9); ws.cell(r,1,f"{methods.get(k,{}).get('name',k)}：{methods.get(k,{}).get('assumption','')}"); ws.cell(r,1).font=Font(name="Arial",color=muted); ws.cell(r,1).alignment=Alignment(wrap_text=True)
    r+=1; ws.merge_cells(start_row=r,start_column=1,end_row=r,end_column=9); ws.cell(r,1,fc.get("disclaimer", "港股缺少同币种 EPS、估值锚或有效汇率时不估算。" if hk else "")); ws.cell(r,1).font=Font(name="Arial",color=red,italic=True); ws.cell(r,1).alignment=Alignment(wrap_text=True)

    # 公司分析
    ws = wb.create_sheet("公司分析"); setup(ws, f"{data.get('name',code)} 公司与经营分析", f"分析期：{profile.get('analysis_period','最新')}｜资料更新：{profile.get('updated_at','')}")
    sections=[("公司简介",profile.get("summary")),("主营业务",profile.get("business")),("主要产品/业务类别",profile.get("products")),("注册地址",profile.get("registered_address")),("办公地址",profile.get("office_address")),("所属地区/官网",f"{profile.get('region','')} · {profile.get('website','')}"),("经营现状",profile.get("current_status")),("未来发展前景",profile.get("outlook")),("主要风险",profile.get("risks")),("分析说明",profile.get("analysis_note"))]
    row=4
    for title,body in sections:
        ws.merge_cells(start_row=row,start_column=1,end_row=row,end_column=2); ws.cell(row,1,title); header(ws.cell(row,1)); row+=1
        ws.merge_cells(start_row=row,start_column=1,end_row=row+1,end_column=12); ws.cell(row,1,body or "暂无"); ws.cell(row,1).font=Font(name="Arial",color=text); ws.cell(row,1).fill=PatternFill("solid",fgColor=panel); ws.cell(row,1).alignment=Alignment(wrap_text=True,vertical="top"); ws.row_dimensions[row].height=36; row+=3
    for c in range(1,13): ws.column_dimensions[get_column_letter(c)].width=13

    # 十大股东
    ws=wb.create_sheet("十大股东"); setup(ws,f"{data.get('name',code)} 最新十大股东",f"报告期：{profile.get('shareholder_period','')}｜{profile.get('shareholder_summary','')}")
    heads=["排名","股东名称","持股数量","持股比例","持股变化","变动比例","股份类型"]
    for j,h in enumerate(heads,1): ws.cell(4,j,h); header(ws.cell(4,j))
    ws.column_dimensions["A"].width=8; ws.column_dimensions["B"].width=55
    for c in range(3,8): ws.column_dimensions[get_column_letter(c)].width=17
    for i,h in enumerate(profile.get("top_shareholders") or [],5):
        vals=[i-4,h.get("name"),h.get("shares"),h.get("ratio"),h.get("change"),h.get("change_ratio"),h.get("share_type")]
        for j,v in enumerate(vals,1): ws.cell(i,j,v); value_style(ws.cell(i,j)); ws.cell(i,j).alignment=Alignment(horizontal="left" if j==2 else "center",wrap_text=True)

    # 全局底色与字体
    for ws in wb.worksheets:
        max_row=max(ws.max_row,60); max_col=max(ws.max_column,12)
        for row in ws.iter_rows(min_row=1,max_row=max_row,min_col=1,max_col=max_col):
            for c in row:
                if c.fill.fill_type is None: c.fill=PatternFill("solid",fgColor=bg)
                if c.value is not None and c.font.color is None: c.font=Font(name="Arial",size=10,color=text)
        ws.sheet_view.zoomScale=90
    out=BytesIO(); wb.save(out); out.seek(0)
    safe_name=re.sub(r'[\\/:*?"<>|]','_',data.get("name",code))
    return out.getvalue(), f"{safe_name}_{code}_财务分析_{datetime.now():%Y%m%d}.xlsx"


def _finite(value):
    """把旧缓存、字符串和非有限值安全转换为浮点数。"""
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _rank_values(payload, key, annual=False, count=None):
    years = payload.get("years") or []
    metrics = payload.get("metrics") if isinstance(payload.get("metrics"), dict) else {}
    values = metrics.get(key) if isinstance(metrics.get(key), list) else []
    result = []
    for index, value in enumerate(values):
        year = years[index] if index < len(years) else ""
        if annual and not (isinstance(year, str) and re.fullmatch(r"\d{4}", year)):
            continue
        number = _finite(value)
        if number is not None:
            result.append(number)
    return result[-count:] if count else result


def _rank_latest(payload, key):
    if payload.get("market") == "港股":
        values = (payload.get("metrics") or {}).get(key) or []
        return _finite(values[-1]) if values else None
    values = _rank_values(payload, key)
    return values[-1] if values else None


def _rank_clip(value, low, high):
    value = _finite(value)
    return None if value is None else max(low, min(high, value))


def _rank_mean(values):
    return statistics.mean(values) if values else None


def _rank_median(values):
    return statistics.median(values) if values else None


def _rank_cagr(values, periods):
    block = values[-min(periods, len(values)):] if values else []
    if len(block) < 2 or block[0] <= 0 or block[-1] <= 0:
        return None
    try:
        result = (block[-1] / block[0]) ** (1 / (len(block) - 1)) - 1
        return result if math.isfinite(result) else None
    except (ValueError, ZeroDivisionError, OverflowError):
        return None


def _positive_share(values):
    return sum(value > 0 for value in values) / len(values) if values else None


def _percentile(values, value, reverse=False):
    sample = sorted(v for v in (_finite(x) for x in values) if v is not None)
    value = _finite(value)
    if value is None or not sample:
        return None
    position = sum(v < value for v in sample) + 0.5 * sum(v == value for v in sample)
    percentile = position / len(sample)
    return 1 - percentile if reverse else percentile


def favorite_rankings(horizon):
    """基于 score_favorites.py 验证模型，动态计算收藏池相对排名。"""
    if horizon not in ("1y", "5y", "10y"):
        raise ValueError("horizon 必须是 1y、5y 或 10y")
    with DB_LOCK, db_conn() as con:
        rows = con.execute("SELECT f.code,COALESCE(NULLIF(s.name,''),f.code) name,s.payload FROM favorites f LEFT JOIN stocks s ON s.code=f.code ORDER BY f.created_at").fetchall()
    records = []
    for row in rows:
        try:
            payload = json.loads(row["payload"] or "{}") if row["payload"] else {}
            if not isinstance(payload, dict): payload = {}
        except (TypeError, ValueError, json.JSONDecodeError):
            payload = {}
        forecast = payload.get("price_forecast") if isinstance(payload.get("price_forecast"), dict) else {}
        composite = forecast.get("composite") if isinstance(forecast.get("composite"), list) else []
        base = _finite(forecast.get("latest_actual_price")) or _finite(payload.get("latest_price"))
        ups = []
        for item in composite:
            median = _finite(item.get("median")) if isinstance(item, dict) else None
            ups.append(median / base - 1 if median is not None and base and base > 0 else None)
        fcf_now = _rank_latest(payload, "free_cash_flow")
        fcf_sign = fcf_now
        if payload.get("market") == "港股":
            # Compare the absolute FCF factor in RMB, without treating missing FX as 1:1.
            fcf_now = _finite((payload.get("metrics") or {}).get("free_cash_flow", [None])[-1])
            fcf_sign = fcf_now
            rate = _finite(payload.get("fx_fcf_cny"))
            fcf_now = fcf_now * rate if fcf_now is not None and rate and rate > 0 else None
        record = {
            "code": row["code"], "name": row["name"] or row["code"], "fcf_sign": fcf_sign,
            "rev_now": _rank_latest(payload, "revenue_growth"), "np_now": _rank_latest(payload, "net_profit_growth"),
            "roe_now": _rank_latest(payload, "roe"), "roic_now": _rank_clip(_rank_latest(payload, "roic"), -.2, .6),
            "ocf_now": _rank_clip(_rank_latest(payload, "ocf_to_profit"), -1, 2), "fcf_now": fcf_now,
            "pe": _rank_clip(payload.get("dynamic_pe"), 0, 120) if (_finite(payload.get("dynamic_pe")) or 0) > 0 else None,
            "div": _rank_clip(_rank_latest(payload, "dividend_yield"), 0, .12),
            "debt": _rank_clip(_rank_latest(payload, "interest_debt_ratio"), 0, 1),
            "cov": _rank_clip(_rank_latest(payload, "interest_coverage"), 0, 20),
            "rev5": _rank_cagr(_rank_values(payload, "revenue", True), 6), "np5": _rank_cagr(_rank_values(payload, "net_profit", True), 6),
            "rev10": _rank_cagr(_rank_values(payload, "revenue", True), 11), "np10": _rank_cagr(_rank_values(payload, "net_profit", True), 11),
            "roe5": _rank_mean(_rank_values(payload, "roe", True, 5)), "roic5": _rank_clip(_rank_mean(_rank_values(payload, "roic", True, 5)), -.2, .6),
            "roe10": _rank_mean(_rank_values(payload, "roe", True, 10)), "roic10": _rank_clip(_rank_mean(_rank_values(payload, "roic", True, 10)), -.2, .6),
            "ocf5": _rank_clip(_rank_median(_rank_values(payload, "ocf_to_profit", True, 5)), -1, 2), "fcf5": _positive_share(_rank_values(payload, "free_cash_flow", True, 5)),
            "ocf10": _rank_clip(_rank_median(_rank_values(payload, "ocf_to_profit", True, 10)), -1, 2), "fcf10": _positive_share(_rank_values(payload, "free_cash_flow", True, 10)),
            "tr": _rank_clip(payload.get("total_return_cagr"), -.3, .6),
            "up1": _rank_clip(ups[0] if ups else None, -.5, 1), "up5": _rank_clip(ups[4] if len(ups) > 4 else None, -.5, 1),
            "forecast_disp": None,
        }
        if composite and base and isinstance(composite[0], dict):
            low, high = _finite(composite[0].get("low")), _finite(composite[0].get("high"))
            record["forecast_disp"] = _rank_clip((high - low) / base if low is not None and high is not None else None, 0, 3)
        records.append(record)
    weights = {
        "1y": {"rev_now": .15, "np_now": .20, "roe_now": .075, "roic_now": .075, "ocf_now": .10, "fcf_now": .05, "pe": .10, "div": .05, "debt": .05, "cov": .05, "up1": .10},
        "5y": {"rev5": .15, "np5": .20, "roe5": .15, "roic5": .15, "ocf5": .08, "fcf5": .07, "debt": .05, "cov": .05, "pe": .05, "div": .02, "up5": .03},
        "10y": {"rev10": .15, "np10": .20, "roe10": .15, "roic10": .20, "ocf10": .10, "fcf10": .10, "debt": .04, "cov": .03, "div": .01, "tr": .02},
    }
    groups = {
        "1y": {"growth": ("rev_now", "np_now"), "quality": ("roe_now", "roic_now"), "cashflow": ("ocf_now", "fcf_now"), "valuation": ("pe", "div", "debt", "cov", "up1")},
        "5y": {"growth": ("rev5", "np5"), "quality": ("roe5", "roic5"), "cashflow": ("ocf5", "fcf5"), "valuation": ("pe", "div", "debt", "cov", "up5")},
        "10y": {"growth": ("rev10", "np10"), "quality": ("roe10", "roic10"), "cashflow": ("ocf10", "fcf10"), "valuation": ("debt", "cov", "div", "tr")},
    }
    reverse = {"pe", "debt", "forecast_disp"}
    weight = weights[horizon]
    for record in records:
        numerator = denominator = coverage = 0.0
        percentiles = {}
        for key, item_weight in weight.items():
            percentile = _percentile([candidate.get(key) for candidate in records], record.get(key), key in reverse)
            percentiles[key] = percentile
            if percentile is not None:
                numerator += item_weight * percentile; denominator += item_weight; coverage += item_weight
        score = 100 * numerator / denominator if denominator else 0.0
        tags = []
        if horizon == "1y":
            if record["np_now"] is not None and record["np_now"] < 0: score -= min(15, abs(record["np_now"]) * 20); tags.append("利润负增长")
            if record["fcf_sign"] is not None and record["fcf_sign"] < 0: score -= 5; tags.append("自由现金流为负")
            if record["ocf_now"] is not None and record["ocf_now"] < .5: score -= 5; tags.append("现金含量偏低")
            if record["pe"] is not None and record["pe"] > 60: score -= 5; tags.append("高估值")
            if record["forecast_disp"] is not None and record["forecast_disp"] > 1: score -= 3; tags.append("预测分歧大")
        else:
            growth_key, fcf_key = ("np5", "fcf5") if horizon == "5y" else ("np10", "fcf10")
            if record[growth_key] is not None and record[growth_key] < 0: score -= 8; tags.append("长期利润收缩")
            if record[fcf_key] is not None and record[fcf_key] < .5: score -= 6; tags.append("现金流稳定性低")
        if coverage < .5: tags.append("数据覆盖偏低")
        record["score"] = round(max(0, min(100, score * (.85 + .15 * coverage))), 2)
        record["coverage"] = round(coverage, 4)
        record["risk_tags"] = tags
        for group, keys in groups[horizon].items():
            values = [percentiles.get(key) for key in keys if percentiles.get(key) is not None]
            record[group] = round(statistics.mean(values), 4) if values else None
    records.sort(key=lambda item: (-item["score"], -item["coverage"], item["code"]))
    result = []
    display_labels = {"1y": "近1年", "5y": "近5年", "10y": "近10年"}
    for rank, record in enumerate(records, 1):
        result.append({key: record.get(key) for key in ("code", "name", "score", "coverage", "risk_tags", "growth", "quality", "cashflow", "valuation")} | {"rank": rank})
    methodology = "各指标在当前全部收藏股中计算百分位，增长、资本回报、现金流、负债/偿息、估值及预测回报按期限加权；缺失指标不计入分母，覆盖率对最终得分作15%的轻度折减，并应用透明风险扣分。银行等行业缺失毛利率、合同负债等字段不会按零分处理。港股自由现金流绝对额折人民币后参与评分；港股用市盈率TTM，A股仍用原动态市盈率。"
    return {"horizon": horizon, "horizon_label": display_labels[horizon], "count": len(result), "rankings": result, "display_metrics": {"growth": "增长百分位", "quality": "资本质量百分位", "cashflow": "现金流百分位", "valuation": "估值/回报百分位"}, "methodology": methodology}


def search_stocks(query):
    q = query.strip()[:80]
    if not q:
        return []
    exact = normalize_code(q)
    with DB_LOCK, db_conn() as con:
        local = (con.execute("SELECT code,name FROM stocks WHERE code=?", (exact,)).fetchall() if exact else
                 con.execute("SELECT code,name FROM stocks WHERE instr(lower(name),lower(?))>0 LIMIT 10", (q,)).fetchall())
    found = {r["code"]: {"code": r["code"], "name": r["name"],
                         "market": "港股" if r["code"].endswith(".HK") else "A股"} for r in local}
    if exact and found:
        return list(found.values())
    params = {"client": "web", "clientType": "webSuggest", "clientVersion": "lastest",
              "pageIndex": 1, "pageSize": 24, "keyword": exact.split(".")[0] if exact else q}
    if exact and exact.endswith(".HK"):
        params["securityFilter"] = 6
    try:
        url = "https://search-codetable.eastmoney.com/codetable/search/web?" + urllib.parse.urlencode(params)
        payload = json.loads(fetch(url))
        if str(payload.get("code")) != "0":
            raise ValueError("证券搜索数据源暂不可用")
        for item in payload.get("result") or []:
            raw, types = str(item.get("code") or ""), item.get("securityType") or []
            market = item.get("securityTypeName") or ""
            if item.get("market") == 116 and 102 in types and re.fullmatch(r"\d{5}", raw) and not raw.startswith("8") and not str(item.get("shortName") or "").endswith("-R"):
                code = raw + ".HK"
            elif market.endswith("A") and re.fullmatch(r"\d{6}", raw) and valid_code(raw):
                code = raw
            else:
                continue
            if exact and code != exact:
                continue
            found[code] = {"code": code, "name": item.get("shortName") or code, "market": market}
    except Exception:
        if not found:
            raise ValueError("证券搜索数据源暂不可用，可输入股票代码后回车直达。")
    return list(found.values())[:16]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[%s] %s" % (self.log_date_time_string(), fmt % args))

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        p = urllib.parse.urlparse(self.path); path = p.path
        try:
            if path == "/":
                b = HTML.encode(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            elif path == "/api/search":
                self.send_json(search_stocks(urllib.parse.parse_qs(p.query).get("q", [""])[0]))
            elif path.startswith("/api/financials/"):
                code = normalize_code(urllib.parse.unquote(path.rsplit("/", 1)[-1])); force = urllib.parse.parse_qs(p.query).get("refresh") == ["1"]
                self.send_json(get_financials(code, force))
            elif path.startswith("/api/company-profile/"):
                code = normalize_code(urllib.parse.unquote(path.rsplit("/", 1)[-1])); force = urllib.parse.parse_qs(p.query).get("refresh") == ["1"]
                self.send_json(get_company_profile(code, force))
            elif path.startswith("/api/export/"):
                code = normalize_code(urllib.parse.unquote(path.rsplit("/", 1)[-1]))
                if not valid_code(code): raise ValueError("无效的 A 股或港股代码")
                content, filename = generate_excel_export(code)
                encoded = urllib.parse.quote(filename)
                self.send_response(200)
                self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{encoded}")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers(); self.wfile.write(content)
            elif path == "/api/favorites":
                with DB_LOCK, db_conn() as con:
                    rows = con.execute("SELECT f.code,COALESCE(s.name,f.code) name FROM favorites f LEFT JOIN stocks s ON s.code=f.code ORDER BY f.created_at DESC").fetchall()
                self.send_json([dict(r) for r in rows])
            elif path == "/api/favorite-rankings":
                horizon = urllib.parse.parse_qs(p.query).get("horizon", ["1y"])[0]
                self.send_json(favorite_rankings(horizon))
            elif path == "/api/cached":
                with DB_LOCK, db_conn() as con:
                    rows = con.execute("SELECT code,name,updated_at FROM stocks ORDER BY updated_at DESC").fetchall()
                self.send_json([dict(r) for r in rows])
            else: self.send_json({"error": "未找到"}, 404)
        except Exception as e: self.send_json({"error": str(e)}, 502)

    def do_POST(self):
        try:
            if self.path.startswith("/api/favorites/"):
                code = normalize_code(urllib.parse.unquote(self.path.rsplit("/", 1)[-1]))
                if not valid_code(code):
                    raise ValueError("无效的 A 股或港股代码")
                with DB_LOCK, db_conn() as con:
                    stock = con.execute("SELECT 1 FROM stocks WHERE code=?", (code,)).fetchone()
                    if not stock:
                        raise ValueError("请先加载该股票的财务数据，再进行收藏")
                    con.execute("INSERT OR IGNORE INTO favorites(code,created_at) VALUES(?,?)", (code, datetime.now().isoformat()))
                self.send_json({"ok": True})
            else: self.send_json({"error": "未找到"}, 404)
        except Exception as e: self.send_json({"error": str(e)}, 400)

    def do_DELETE(self):
        try:
            code = normalize_code(urllib.parse.unquote(self.path.rsplit("/", 1)[-1]))
            if not valid_code(code):
                raise ValueError("无效的 A 股或港股代码")
            if self.path.startswith("/api/favorites/"):
                with DB_LOCK, db_conn() as con: con.execute("DELETE FROM favorites WHERE code=?", (code,))
                self.send_json({"ok": True})
            elif self.path.startswith("/api/cached/"):
                with DB_LOCK, db_conn() as con:
                    con.execute("DELETE FROM favorites WHERE code=?", (code,))
                    con.execute("DELETE FROM stocks WHERE code=?", (code,))
                    con.execute("DELETE FROM company_profiles WHERE code=?", (code,))
                self.send_json({"ok": True})
            else: self.send_json({"error": "未找到"}, 404)
        except Exception as e: self.send_json({"error": str(e)}, 400)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--port", type=int, default=DEFAULT_PORT); parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(); init_db(); server = ThreadingHTTPServer((HOST, args.port), Handler)
    url = f"http://{HOST}:{args.port}"; print(f"A股财务望远镜已启动：{url}\n数据库：{DB_PATH}\n按 Ctrl+C 停止。")
    if not args.no_browser: threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: print("\n已停止。")
    finally: server.server_close()

if __name__ == "__main__": main()
