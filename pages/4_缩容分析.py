# pages/4_缩容分析.py
# 最终版本: 将快速查询修改为精确匹配
from urllib.parse import quote_plus

import streamlit as st
import pandas as pd
import toml
import io
import concurrent.futures
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from collections import defaultdict
import itertools

from components.page_head import render_page_header
from css import hide
from userLogin import authenticator

# ==============================================================================
# 1. 导入项目中的工具函数和常量
# ==============================================================================
try:
    from appUtils.site.site_config_utils import preload_all_port_data, load_esn_site_mapping
    from appUtils.site.shrink_utils import analyze_optimization_for_sites
    from appUtils.site import schema_config as sc
except ImportError:
    st.error("错误：无法导入 'utils' 目录下的工具函数或 schema_config 文件。请确保项目结构正确。")
    st.stop()


# 隐藏右上角streamlit标识
hide()

authenticator.page_guard()


authenticator.initialize_session_state()
if not authenticator.is_logged_in():
    st.warning("请先登录才能访问此页面。")
    st.stop()


# ==============================================================================
# 2. 配置与数据加载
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


def preload_board_model_cache(engine: Engine) -> dict:
    """
    【最终版本】根据 sc.BBUConfig 配置，从BBU宽表预加载全网板卡型号数据。
    """
    st.write("  - 正在预加载全网板卡型号数据 (BBU宽表模式)...")
    board_model_cache = {}
    try:
        slot_columns = [f"`{sc.BBUConfig.SLOT.format(i=i)}`" for i in sc.BBUConfig.SLOT_NUMBERS]
        site_name_col = f"`{sc.BBUConfig.SITE_NAME}`"
        query = text(f"SELECT {site_name_col}, {', '.join(slot_columns)} FROM `{sc.BBUConfig.TABLE_NAME}`")
        with engine.connect() as conn:
            df = pd.read_sql(query, conn)
        for _, row in df.iterrows():
            site_name = row[sc.BBUConfig.SITE_NAME]
            for slot_num in sc.BBUConfig.SLOT_NUMBERS:
                slot_col_name = sc.BBUConfig.SLOT.format(i=slot_num)
                board_name = row[slot_col_name]
                if pd.notna(board_name) and str(board_name).strip():
                    key = (site_name, str(slot_num))
                    board_model_cache[key] = str(board_name).strip()
        st.write(f"    ✅ 成功从 {len(df)} 个站点记录中，预加载 {len(board_model_cache)} 条板卡型号信息。")
        return board_model_cache
    except AttributeError:
        st.error(
            "    ❌ 预加载板卡型号数据时出错: 'sc.BBUConfig' 中缺少必要的属性 (如 TABLE_NAME, SITE_NAME 等)。请检查您的 schema_config.py 文件。")
        return {}
    except Exception as e:
        st.error(f"    ❌ 预加载板卡型号数据时出错: {e}。请检查 sc.BBUConfig 中的表名和列名是否正确。")
        return {}


@st.cache_data(ttl=3600)
def load_prerequisites_for_shrink(_engine: Engine):
    """加载并缓存缩容分析所需的所有数据。"""
    with st.spinner("正在初始化缩容模块缓存 (端口占用、ESN映射、板卡型号)..."):
        try:
            port_cache = preload_all_port_data(_engine)
            board_model_cache = preload_board_model_cache(_engine)
            esn_to_sites_map, site_to_esn_map = load_esn_site_mapping(_engine)
            if not port_cache: st.warning("端口占用数据为空。")
            if not board_model_cache: st.warning("板卡型号数据为空，“快速查询”功能可能无法使用。")
            return port_cache, esn_to_sites_map, site_to_esn_map, board_model_cache
        except Exception as e:
            st.error(f"加载基础数据时出错: {e}")
            return {}, {}, {}, {}


# ==============================================================================
# 3. 缩容分析核心函数
# ==============================================================================
def run_full_shrink_check(engine: Engine, port_cache: dict, esn_to_sites_map: dict) -> pd.DataFrame:
    # ... (此函数无需改动) ...
    if not port_cache: return pd.DataFrame()
    sites_by_esn = esn_to_sites_map.copy()
    all_sites_in_esn_map = {site for sites in sites_by_esn.values() for site in sites}
    all_sites_in_db = {key[0] for key in port_cache.keys()}
    standalone_sites = all_sites_in_db - all_sites_in_esn_map
    for site in standalone_sites: sites_by_esn[f"standalone_{site}"] = [site]
    if not sites_by_esn: return pd.DataFrame()
    esn_list = list(sites_by_esn.keys())
    return execute_analysis_concurrently(engine, port_cache, sites_by_esn, esn_list)


def run_targeted_shrink_check(engine: Engine, port_cache: dict, esn_to_sites_map: dict, site_to_esn_map: dict,
                              target_board_model: str, board_model_cache: dict) -> pd.DataFrame:
    if not board_model_cache:
        st.error("板卡型号缓存为空，无法执行快速查询。")
        return pd.DataFrame()
    if not target_board_model:
        st.warning("请输入要查询的板卡型号。")
        return pd.DataFrame()

    with st.spinner(f"正在 {len(board_model_cache)} 条记录中精确定位 '{target_board_model}' 的站点..."):
        sites_with_target_board = set()

        # ## ========================[修改点 1: 后端逻辑]========================
        # 将模糊搜索 `in` 改为精确匹配 `==`
        # 使用 .strip() 清除两边的空格，并用 .lower() 实现不区分大小写的精确匹配
        search_term = target_board_model.strip().lower()
        for key, board_model in board_model_cache.items():
            if board_model.strip().lower() == search_term:
                sites_with_target_board.add(key[0])
        # ## ==================================================================

    if not sites_with_target_board:
        st.success(f"在全网中未发现安装了 '{target_board_model}' 的基站。")
        return pd.DataFrame()

    # ... (后续逻辑无需改动) ...
    target_sites_to_analyze = {}
    for site in sites_with_target_board:
        esn = site_to_esn_map.get(site)
        if esn:
            target_sites_to_analyze[esn] = esn_to_sites_map[esn]
        else:
            target_sites_to_analyze[f"standalone_{site}"] = [site]
    esn_list = list(target_sites_to_analyze.keys())
    st.info(
        f"已定位到 {len(sites_with_target_board)} 个相关站点，共形成 {len(esn_list)} 个分析单元。开始进行缩容潜力计算...")
    return execute_analysis_concurrently(engine, port_cache, target_sites_to_analyze, esn_list)


def execute_analysis_concurrently(engine: Engine, port_cache: dict, sites_to_process: dict,
                                  esn_list: list) -> pd.DataFrame:
    # ... (此函数无需改动) ...
    all_results = []
    total_esns = len(esn_list)
    progress_bar = st.progress(0, text=f"准备分析 {total_esns} 个站址单元...")

    def process_esn(esn_key, site_list):
        try:
            with engine.connect() as conn:
                return analyze_optimization_for_sites(site_list, conn, port_cache)
        except Exception as e:
            print(f"分析站址 {esn_key} 的缩容潜力时出错: {e}")
            return None

    MAX_WORKERS = 8
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        future_to_esn = {executor.submit(process_esn, esn, sites_to_process[esn]): esn for esn in esn_list}
        for i, future in enumerate(concurrent.futures.as_completed(future_to_esn)):
            esn = future_to_esn[future]
            display_name = esn if not esn.startswith('standalone_') else sites_to_process[esn][0]
            progress_bar.progress((i + 1) / total_esns, text=f"({i + 1}/{total_esns}) 正在分析站址: {display_name}")
            try:
                if (results := future.result()) is not None: all_results.extend(results)
            except Exception as exc:
                st.error(f"站址 {esn} 的分析任务执行失败: {exc}")
    progress_bar.empty()
    return pd.DataFrame(all_results) if all_results else pd.DataFrame()


def to_excel(df: pd.DataFrame) -> bytes:
    # ... (此函数无需改动) ...
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='分析结果')
    return output.getvalue()


# ==============================================================================
# 4. Streamlit 主界面
# ==============================================================================
def main():
    # --- 页面基础配置 ---
    st.set_page_config(
        layout="wide",
        page_title="缩容分析",
        initial_sidebar_state="expanded"
    )

    render_page_header("全网板卡缩容分析")

    st.info("本工具提供两种分析模式：**全网扫描**用于全面分析和探索；**快速查询**用于快速定位特定型号的板卡。")

    engine = get_engine()
    port_cache, esn_to_sites_map, site_to_esn_map, board_model_cache = load_prerequisites_for_shrink(engine)

    tab1, tab2 = st.tabs(["**模式一: 全网扫描**", "**模式二: 快速查询**"])
    with tab1:
        st.subheader("进行全网扫描", divider="blue")
        st.markdown("分析全网所有站址，找出 **所有** 可缩容的板卡。**首次运行较慢**。")
        if st.button("🔬 开始全网扫描", type="primary", use_container_width=True):
            if 'scan_results' in st.session_state: del st.session_state['scan_results']
            if 'last_action' in st.session_state: del st.session_state['last_action']
            with st.spinner("正在执行全网扫描，过程可能需要几分钟，请稍候..."):
                results = run_full_shrink_check(engine, port_cache, esn_to_sites_map)
                st.session_state['scan_results'] = results
                st.session_state['last_action'] = 'full_scan'
                st.rerun()
    with tab2:
        st.subheader("执行特定板卡快速查询", divider="blue")
        st.markdown("直接在全网数据中查找 **特定型号** 的板卡并分析。**速度快**，适合目标明确的查询。")

        # ## ========================[修改点 2: 前端提示]========================
        # 修改 placeholder 和 help 文本，告知用户现在是精确匹配
        board_name_query = st.text_input(
            "请输入要查询的板卡完整型号",
            placeholder="例如: UMPT, LMPT, UBBPg2a",
            key="board_query",
            help="不区分大小写，但需要输入完整的型号进行精确匹配。例如，输入 'UBBP' 无法匹配到 'UBBPg2a'。"
        )
        # ## ==================================================================

        if st.button("🚀 执行快速查询", use_container_width=True):
            if 'scan_results' in st.session_state: del st.session_state['scan_results']
            if 'last_action' in st.session_state: del st.session_state['last_action']
            results = run_targeted_shrink_check(engine, port_cache, esn_to_sites_map, site_to_esn_map, board_name_query,
                                                board_model_cache)
            st.session_state['scan_results'] = results
            st.session_state['last_action'] = 'targeted_scan'
            st.session_state['last_query'] = board_name_query
            st.rerun()

    if 'last_action' in st.session_state:
        # ... (结果展示区无需改动) ...
        st.header("分析结果", divider='rainbow')
        results_df = st.session_state.get('scan_results', pd.DataFrame())
        file_suffix = "分析报告"
        if st.session_state['last_action'] == 'full_scan':
            st.subheader("全网板卡缩容分析汇总")
            file_suffix = "全网"
        elif st.session_state['last_action'] == 'targeted_scan':
            query = st.session_state.get('last_query', '')
            st.subheader(f"查询板卡型号 \"{query}\" 的结果")
            file_suffix = query
        if results_df.empty:
            st.success("分析完成，未发现匹配的可缩容板卡资源。")
        else:
            st.dataframe(results_df, use_container_width=True, height=600)
            st.download_button(
                label=f"📥 下载当前报告 ({len(results_df)} 条记录)",
                data=to_excel(results_df),
                file_name=f"板卡缩容分析报告_{file_suffix}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )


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