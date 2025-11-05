# pages/3_扩容分析.py

import streamlit as st
import pandas as pd
import toml
import io
import math
import contextlib
from datetime import date
import pymysql
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from components.page_head import render_page_header
from css import hide
from userLogin import authenticator

# ==============================================================================
# 1. 导入项目中的工具函数
# utils文件夹中的函数需要能被此脚本访问
# ==============================================================================
try:
    from appUtils.site import schema_config as sc, site_config_utils as scu
    from appUtils.site.board_config_utils import load_board_configs_to_cache
    from appUtils.site.site_config_utils import preload_all_port_data, extract_max_tr_value, map_tr_to_standard, \
        load_esn_site_mapping
    from appUtils.site.bandwidth_utils import calculate_site_bandwidth_capacity
    from appUtils.site.hard_expansion_utils import get_boards_in_sites, display_results_summary, \
        find_all_available_boards_in_network
except ImportError:
    st.error("错误：无法导入 'utils' 目录下的工具函数。请确保项目结构正确。")
    st.stop()

# 隐藏右上角streamlit标识
hide()

authenticator.page_guard()

# ==============================================================================
# 2. 配置与数据加载 (已整合和优化)
# ==============================================================================
@st.cache_resource
def get_engine() -> Engine:
    """创建并缓存数据库连接引擎"""
    try:
        if 'DB_USER' in st.secrets:
            config = st.secrets
        else:
            with open('secrets.toml', 'r', encoding='utf-8') as f:
                config = toml.load(f)

        # --- 关键修复 1: URL 编码密码中的特殊字符 (例如 '@') ---
        password_encoded = quote_plus(config['DB_PASSWORD'])

        # --- 关键修复 2: 切换到 'mysql+pymysql' 驱动 ---
        db_connection_str = (
            f"mysql+pymysql://{config['DB_USER']}:{password_encoded}@"
            f"{config['DB_HOST']}:{config['DB_PORT']}/{config['DB_NAME']}"
        )

        # --- 关键修复 3: 添加 connect_args 来禁用 SSL ---
        engine = create_engine(
            db_connection_str,
            pool_recycle=3600,
            connect_args={
                'ssl': False,
                'connect_timeout': 10  # (保留 4_缩容分析.py 中的超时设置)
            }
        )

        # 测试连接
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return engine

    except Exception as e:
        # 现在的报错会更清晰
        st.error(f"数据库连接失败 (PyMySQL): {e}")
        st.stop()


@st.cache_data(ttl=3600)
def load_thresholds():
    """从TOML文件加载并解析业务阈值。"""
    try:
        with open('thresholds.toml', 'r', encoding='utf-8') as f:
            config = toml.load(f)

        thresholds_dict = {}
        for item in config.get('thresholds', []):
            key = (item['band'], item['tr_type'])
            value = (item['traffic'], item['prb'], item['users'])
            thresholds_dict[key] = value

        return thresholds_dict
    except Exception as e:
        st.error(f"解析阈值文件 'thresholds.toml' 时出错: {e}")
        st.stop()


@st.cache_data(ttl=3600)
def load_prerequisites_for_diagnosis(_engine: Engine):
    """加载并缓存诊断所需的所有先决条件数据。"""
    with st.spinner("正在初始化诊断模块缓存 (板卡配置、端口、备件、ESN映射)..."):
        try:
            board_capabilities_df = load_board_configs_to_cache(_engine)
            port_cache = preload_all_port_data(_engine)
            all_available_boards_cache = find_all_available_boards_in_network(_engine, port_cache)
            esn_to_sites_map, site_to_esn_map = load_esn_site_mapping(_engine)
            if not esn_to_sites_map:
                st.warning("ESN 与基站的映射关系为空，共站址分析将不可用。")
            return port_cache, all_available_boards_cache, board_capabilities_df, esn_to_sites_map, site_to_esn_map
        except Exception as e:
            st.error(f"加载诊断所需的基础数据时出错: {e}")
            return {}, pd.DataFrame(), pd.DataFrame(), {}, {}


# ==============================================================================
# 3. 扩容需求检查核心类 (来自原 '3_扩容分析.py')
# ==============================================================================
class BaseStationAnalyzer:
    def __init__(self, engine: Engine, thresholds: dict):
        self.engine = engine
        self.thresholds = thresholds

    def get_station_load(self) -> dict:
        """获取固定日期范围 (2025-08-18至2025-08-24) 的基站负载信息。"""
        start_date, end_date = '2025-08-18', '2025-08-24'
        table_name = sc.Perf5GLoad.TABLE_NAME
        st.info(f"查询的固定时间范围: {start_date} 到 {end_date}")
        query = text(f"""
        SELECT 
            `{sc.Perf5GLoad.BASE_STATION_NAME}` as site_name, `{sc.Perf5GLoad.DATE}`,
            `{sc.Perf5GLoad.DL_PRB_UTIL}` as prb_util, `{sc.Perf5GLoad.AVG_USER_COUNT}` as users,
            `{sc.Perf5GLoad.RLC_TRAFFIC_GB}` as traffic
        FROM `{table_name}`
        WHERE `{sc.Perf5GLoad.DATE}` >= DATE(:start_date) AND `{sc.Perf5GLoad.DATE}` < DATE_ADD(DATE(:end_date), INTERVAL 1 DAY)
        ORDER BY `{sc.Perf5GLoad.BASE_STATION_NAME}`, `{sc.Perf5GLoad.DATE}`
        """)
        try:
            with self.engine.connect() as conn:
                df = pd.read_sql(query, conn, params={'start_date': start_date, 'end_date': end_date})
            if df.empty:
                st.warning(f"表 {table_name} 中没有找到指定日期范围的数据。")
                return {}
        except Exception as e:
            st.error(f"查询表 {table_name} 时出错: {e}")
            return {}

        for col in ['prb_util', 'users', 'traffic']:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0.0)
        df[sc.Perf5GLoad.DATE] = pd.to_datetime(df[sc.Perf5GLoad.DATE]).dt.date
        return {site_name: data.to_dict('records') for site_name, data in df.groupby('site_name')}

    def is_weekend_day(self, date_obj: date) -> bool:
        return date_obj.weekday() >= 5

    def check_expansion_need(self, station_config: dict, station_load: dict) -> list[dict]:
        results = []
        for site_name, config in station_config.items():
            if site_name not in station_load: continue

            band = config.get('band', 'N/A')
            tr_type_mapped = config.get('tr_type', 'N/A')
            tr_type_exact = config.get('tr_type_exact', tr_type_mapped)
            key = (band, "Any") if band == "2.1G" else (band, tr_type_mapped)

            if key not in self.thresholds: continue

            traffic_thresh, prb_thresh, users_thresh = self.thresholds[key]
            daily_data = station_load[site_name]
            if not daily_data: continue

            df_daily_records = pd.DataFrame(daily_data)

            # 【已修复】恢复按天分组，计算每日最大值的逻辑
            daily_summary = df_daily_records.groupby(sc.Perf5GLoad.DATE).agg(
                max_traffic=pd.NamedAgg(column='traffic', aggfunc='max'),
                max_prb=pd.NamedAgg(column='prb_util', aggfunc='max'),
                max_user=pd.NamedAgg(column='users', aggfunc='max')
            ).reset_index()

            weekday_meet, weekend_meet = 0, 0
            # 遍历每日汇总数据，而不是原始记录
            for _, row in daily_summary.iterrows():
                if row['max_traffic'] >= traffic_thresh and row['max_prb'] > prb_thresh and row[
                    'max_user'] >= users_thresh:
                    if self.is_weekend_day(row[sc.Perf5GLoad.DATE]):
                        weekend_meet += 1
                    else:
                        weekday_meet += 1

            needs_expansion = (weekday_meet >= 4) or (weekend_meet >= 2)

            results.append({
                'site_name': site_name, 'band': band, 'tr_type': tr_type_mapped, 'tr_type_exact': tr_type_exact,
                'traffic': round(df_daily_records['traffic'].max(), 2),
                'prb_util': round(df_daily_records['prb_util'].max(), 2),
                'users': round(df_daily_records['users'].max(), 2),
                'max_users': round(df_daily_records['users'].max(), 2),
                'weekday_meet_condition': weekday_meet,
                'weekend_meet_condition': weekend_meet,
                'needs_expansion': needs_expansion,
            })
        return results


# ==============================================================================
# 4. 扩容方案诊断核心函数 (来自原 '4_缩容分析.py')
# ==============================================================================
def get_sites_from_df(df: pd.DataFrame):
    sites = []
    required_cols = ['site_name', 'band', 'tr_type_exact', 'max_users']
    if not all(col in df.columns for col in required_cols):
        st.error(f"数据缺少必要列。请确保包含: {', '.join(required_cols)}")
        st.stop()
    for _, row in df.iterrows():
        tr_type_str = str(row.get('tr_type_exact', ''))
        max_tr_val = extract_max_tr_value(tr_type_str)
        band_from_file = row.get('band')
        standard_band = {'3500M': '3.5G', '2100M': '2.1G'}.get(band_from_file, band_from_file)
        sites.append({
            "site_name": row.get('site_name'), "band": standard_band, "tr_type_str": tr_type_str,
            "max_users": float(row.get('max_users', 0.0)),
            "tr_type_exact": f"{max_tr_val}TR" if max_tr_val > 0 else 'Any',
            "tr_type_mapped": map_tr_to_standard(max_tr_val) if max_tr_val > 0 else 'Any'
        })
    return sites


def calculate_min_added_cells(original_cells, avg_users_per_cell, target_users, capacity_factor=1.3):
    if not all([original_cells > 0, target_users, target_users > 0, capacity_factor > 0]): return 0
    term1 = avg_users_per_cell
    term2 = target_users / capacity_factor
    if term1 <= term2: return 0
    rhs = (capacity_factor / target_users) * original_cells * (term1 - term2)
    return int(math.ceil(rhs))


def run_diagnosis(sites_df: pd.DataFrame, engine, port_cache: dict, all_available_boards_cache: pd.DataFrame,
                  board_capabilities_df: pd.DataFrame, esn_to_sites_map: dict, site_to_esn_map: dict):
    """对需要扩容的基站列表进行诊断，找出硬扩容方案。"""
    thresholds_config = {k: {'users': v[2]} for k, v in load_thresholds().items()}
    sites_to_process = get_sites_from_df(sites_df)
    if not sites_to_process:
        st.warning("待诊断的基站列表为空。")
        return pd.DataFrame()

    all_hard_expansion_results = []
    processed_esn = set()
    progress_bar = st.progress(0, text="正在准备诊断...")
    total_sites = len(sites_to_process)

    with engine.connect() as conn:
        for i, site_info in enumerate(sites_to_process):
            site_name = site_info['site_name']
            progress_bar.progress((i + 1) / total_sites, text=f"({i + 1}/{total_sites}) 诊断基站: {site_name}")

            target_esn = site_to_esn_map.get(site_name)
            if target_esn and target_esn in processed_esn:
                st.info(f"基站 {site_name} 所在的站址 (ESN: {target_esn}) 已分析过，跳过。")
                continue

            co_located_sites = esn_to_sites_map.get(target_esn, [site_name]) if target_esn else [site_name]
            if target_esn: processed_esn.add(target_esn)

            expander_title = f"({i + 1}/{total_sites}) 诊断站址: {target_esn or 'N/A'} (包含: {', '.join(co_located_sites)})"
            with st.expander(expander_title):
                log_stream = io.StringIO()
                with contextlib.redirect_stdout(log_stream):
                    try:
                        print(f"============== 开始诊断 ESN: {target_esn} (主基站: {site_name}) ==============")
                        target_band, tr_type_mapped, avg_users_per_cell = site_info['band'], site_info[
                            'tr_type_mapped'], site_info['max_users']

                        total_site_summary = {"used_ports": 0, "remaining_ports": 0}
                        total_bw_cap = 0
                        for s_name in co_located_sites:
                            current_site_summary = get_boards_in_sites(s_name, engine, port_cache)
                            if current_site_summary:
                                total_site_summary["used_ports"] += current_site_summary.get("used_ports", 0)
                                total_site_summary["remaining_ports"] += current_site_summary.get("remaining_ports", 0)

                            slot_bw_caps = calculate_site_bandwidth_capacity(conn, board_capabilities_df, s_name,
                                                                             site_info['tr_type_str'])
                            total_bw_cap += sum(slot_bw_caps.values())

                        print(
                            f"站址资源汇总: 总已用端口={total_site_summary['used_ports']}, 总剩余端口={total_site_summary['remaining_ports']}, 总带宽容量={total_bw_cap}小区")

                        needs_hard_expansion = True
                        used_ports = total_site_summary.get("used_ports", 0)
                        if used_ports > 0:
                            target_users = thresholds_config.get((target_band, tr_type_mapped), {}).get(
                                'users') or thresholds_config.get((target_band, 'Any'), {}).get('users')
                            if target_users:
                                needed_cells = calculate_min_added_cells(used_ports, avg_users_per_cell, target_users)
                                print(f"计算详情: 需新增 {needed_cells} 小区 (基于目标用户数 {target_users})")
                                if needed_cells == 0:
                                    print("✅ 诊断结论:【无需扩容】。")
                                    needs_hard_expansion = False
                                elif total_site_summary[
                                    "remaining_ports"] >= needed_cells and total_bw_cap >= needed_cells:
                                    print("✅ 诊断结论:【可软扩容】。")
                                    needs_hard_expansion = False
                                else:
                                    print("ℹ️ 诊断结论:【需硬扩容】。")
                            else:
                                print("⚠️ 警告: 未找到目标用户数阈值，假定需要硬扩容。")
                        else:
                            print("ℹ️ 诊断结论: 未找到端口信息，假定需要硬扩容。")

                        if needs_hard_expansion:
                            print(f"\n🔍 正在寻找硬扩容方案...")
                            donor_boards_df = all_available_boards_cache[
                                (~all_available_boards_cache['site_name'].isin(co_located_sites)) &
                                (all_available_boards_cache['tr_type_exact'] == site_info['tr_type_exact']) &
                                (all_available_boards_cache['band'] == target_band)
                                ].copy()

                            if not donor_boards_df.empty:
                                display_results_summary(donor_boards_df)
                                donor_boards_df['target_expansion_site'] = site_name
                                all_hard_expansion_results.extend(donor_boards_df.to_dict('records'))
                            else:
                                print(f"🤷 未在资源池中找到符合条件的备用板卡。")

                        print(f"============== 诊断完成: ESN {target_esn} ==============\n")

                    except Exception as e:
                        print(f"处理站址 {target_esn} 时出错: {e}")
                st.code(log_stream.getvalue(), language='bash')

    progress_bar.empty()
    if not all_hard_expansion_results: return pd.DataFrame()
    hard_expansion_df = pd.DataFrame(all_hard_expansion_results)
    column_rename_map = {'target_expansion_site': '扩容目标基站', 'site_name': '备件所在基站', 'notch': '槽位号',
                         'board_type': '板卡型号', 'actual_antenna_type': '板卡支持TR', 'band': '板卡支持频段',
                         'total_ports': '总端口数', 'remaining_ports': '可用端口数'}
    hard_expansion_df.rename(columns=column_rename_map, inplace=True)
    return hard_expansion_df.reindex(columns=list(column_rename_map.values())).drop_duplicates()


# ==============================================================================
# 5. 辅助函数和 Streamlit 主界面
# ==============================================================================
def to_excel(df: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='分析结果')
    return output.getvalue()


def display_debug_analysis(debug_info: dict):
    """显示无结果时的调试信息。"""
    config_count = debug_info.get('config_count', 0)
    load_count = debug_info.get('load_count', 0)
    station_config = debug_info.get('station_config', {})
    station_load = debug_info.get('station_load', {})

    st.error("❌ 分析完成，但未识别出任何需要扩容的基站。请参考下方的调试报告。")
    with st.expander("🔍 调试分析报告", expanded=True):
        st.markdown(f"- **基站配置 (Config) 数量**: **{config_count}**")
        st.markdown(f"- **基站负载 (Load) 数据数量**: **{load_count}**")
        matched_sites = set(station_config.keys()) & set(station_load.keys())
        st.markdown(f"- **配置/负载都存在的基站数**: **{len(matched_sites)}**")
        if not matched_sites and (config_count > 0 and load_count > 0):
            st.warning("⚠️ **匹配失败**：配置表和负载表中的 `site_name` 没有交集。")
        st.success("✅ 所有基站均已成功分析，但**没有一个基站满足扩容条件**。")
        st.markdown("👉 **可能原因**：网络负载低于预期，或您在 `thresholds.toml` 文件中设置的阈值过高。")


def main():
    # --- 页面基础配置 ---
    st.set_page_config(
        layout="wide",
        page_title="基站扩容分析",
        initial_sidebar_state="expanded"
    )

    render_page_header("扩容分析")

    st.markdown("本工具分两步执行：首先 **检查** 出需要扩容的基站，然后您可以选择对这些基站 **诊断** 出具体的硬扩容方案。")
    engine = get_engine()

    # --- 步骤 1: 检查扩容需求 ---
    if st.button("开始检查", type="primary", use_container_width=True):
        with st.spinner("正在执行扩容需求分析..."):
            thresholds = load_thresholds()
            analyzer = BaseStationAnalyzer(engine, thresholds)
            station_config = scu.get_station_config(analyzer.engine)
            station_load = analyzer.get_station_load()

            if not station_config or not station_load:
                debug_data = {'config_count': len(station_config), 'load_count': len(station_load),
                              'station_config': station_config, 'station_load': station_load}
                st.session_state['analysis_results'] = pd.DataFrame()
                st.session_state['debug_data'] = debug_data
            else:
                results = analyzer.check_expansion_need(station_config, station_load)
                full_results_df = pd.DataFrame(results)
                st.session_state['analysis_results'] = full_results_df
                st.session_state.pop('debug_data', None)

        st.session_state['analysis_run'] = True
        st.rerun()

    if st.session_state.get('analysis_run', False):
        results_df = st.session_state.get('analysis_results', pd.DataFrame())

        if results_df.empty:
            debug_data = st.session_state.get('debug_data')
            if debug_data:
                display_debug_analysis(debug_data)
            else:
                st.success("✅ 分析完成，未发现任何需要扩容的基站。")
            return

        st.success(f"检查完成！共分析 **{len(results_df)}** 个基站。")
        expansion_needed_df = results_df[results_df['needs_expansion'] == True].copy()

        tab1, tab2 = st.tabs(
            [f"📈 需要扩容的基站 ({len(expansion_needed_df)})", f"📑 所有基站分析总览 ({len(results_df)})"])
        with tab1:
            st.dataframe(expansion_needed_df, use_container_width=True)
        with tab2:
            st.dataframe(results_df, use_container_width=True)

        st.download_button(label="📥 下载完整检查报告 (Excel)", data=to_excel(results_df),
                           file_name=f"基站扩容检查报告_{date.today()}.xlsx", use_container_width=True)

        # --- 步骤 2: 生成硬扩容方案 ---
        if not expansion_needed_df.empty:
            st.session_state['expansion_needed_df'] = expansion_needed_df  # 存储需要诊断的数据
            st.info(f"已识别出 **{len(expansion_needed_df)}** 个需要扩容的基站。点击下方按钮为它们生成具体的硬扩容建议。")

            if st.button("💡 开始诊断", use_container_width=True, type="primary"):
                st.session_state['diagnosis_run'] = True
                st.rerun()

    if st.session_state.get('diagnosis_run', False):
        st.subheader("硬扩容建议汇总")
        df_to_diagnose = st.session_state.get('expansion_needed_df', pd.DataFrame())
        if not df_to_diagnose.empty:
            port_cache, all_boards_cache, board_caps_df, esn_map, site_map = load_prerequisites_for_diagnosis(engine)
            diagnosis_results = run_diagnosis(df_to_diagnose, engine, port_cache, all_boards_cache, board_caps_df,
                                              esn_map, site_map)
            st.session_state['diagnosis_results'] = diagnosis_results

            if diagnosis_results.empty:
                st.success("诊断完成，未生成任何硬扩容建议。可能所有基站均可软扩容或网络中无合适备件。")
            else:
                st.dataframe(diagnosis_results, use_container_width=True)
                st.download_button(label="📥 下载扩容方案报告 (Excel)", data=to_excel(diagnosis_results),
                                   file_name=f"硬扩容方案报告_{date.today()}.xlsx", use_container_width=True)
        # 防止重复运行
        st.session_state.pop('diagnosis_run', None)


if __name__ == "__main__":
    main()


# 自定义蓝色按钮的CSS
    st.markdown("""
         <style>
             div.stButton > button:first-child {
                background-color: #ECF5FF; /* 非常淡的蓝色背景 */
                color: #409EFF;/* 主蓝色文字 */
                border: none; /* 无边框，更简洁 */
                border-radius: 0.5rem;
             }
             div.stButton > button:first-child:hover {
                 background-color: #66b1ff; /* 鼠标悬停时稍亮 */
                 color: white;
                 border: none;
             }
         </style>""", unsafe_allow_html=True)