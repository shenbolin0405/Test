# utils/site/bandwidth_utils.py
"""
此模块包含用于计算基站带宽容量和扩容潜力的核心工具函数。
新增了根据小区配置计算容量乘数的功能。
"""

# ==============================================================================
# 1. 模块导入
# ==============================================================================
import sys
import re
import pandas as pd
import streamlit as st
from sqlalchemy.engine import Connection
from sqlalchemy import text
from collections import defaultdict, Counter

# 引用同级目录下的其他工具函数和配置
from appUtils.site.board_config_utils import get_board_optical_ports, clean_board_name
from appUtils.site import schema_config as sc

# ==============================================================================
# 2. 带宽容量计算相关函数 (原有函数, 保持不变)
# ==============================================================================
ITEM_TO_ADD_SIZE = 40
DEFAULT_BOX_GROUP = ['6*100']


def get_initial_state_requirements(state_string):
    """解析初始状态字符串，计算所需的最少“箱子”数和最大“箱子”容量。"""
    if not state_string: return {'boxes_needed': 0, 'max_size': 0}
    boxes_needed, max_size = 0, 0
    for part in state_string.split('+'):
        count, size = [int(x) for x in part.split('*')]
        boxes_needed += count
        if size > max_size: max_size = size
    return {'boxes_needed': boxes_needed, 'max_size': max_size}


def simulate_packing_with_initial_state(group, initial_state_str, item_to_add_size, max_total_items):
    """模拟在给定初始状态下，向一组“箱子”中填充新物品，并返回填充的物品数量。"""
    boxes = [{'fill': 0, 'items': 0} for _ in range(group['count'])]
    current_box_index, current_items_total = 0, 0
    if initial_state_str:
        for part in initial_state_str.split('+'):
            count, size = [int(x) for x in part.split('*')]
            for _ in range(count):
                if current_box_index < len(boxes):
                    boxes[current_box_index]['fill'] = size
                    boxes[current_box_index]['items'] = 1
                    current_items_total += 1
                    current_box_index += 1
    items_added_count = 0
    for box in boxes:
        if current_items_total >= max_total_items: break
        while (group['capacity'] - box['fill']) >= item_to_add_size:
            box['fill'] += item_to_add_size
            box['items'] += 1
            current_items_total += 1
            items_added_count += 1
            if current_items_total >= max_total_items: break
    return items_added_count


def calculate_best_group_for_expansion(box_group_strings, initial_state_string, item_to_add_size, max_total_items):
    """从多个可用的“箱子组”中，选择一个能容纳最多新物品的最佳组。"""
    requirements = get_initial_state_requirements(initial_state_string)
    valid_groups = []
    for group_str in box_group_strings:
        match = re.match(r'(\d+)\*(\d+)', group_str)
        if match:
            num_boxes, capacity = [int(x) for x in match.groups()]
        elif group_str.isdigit():
            num_boxes, capacity = 1, int(group_str)
        else:
            continue
        if (num_boxes >= requirements['boxes_needed']) and (capacity >= requirements['max_size']):
            valid_groups.append({'str_repr': group_str, 'count': num_boxes, 'capacity': capacity})
    if not valid_groups: return {'group_str': '无', 'items_placed': 0}
    best_result = {'group_str': None, 'items_placed': -1}
    for group in valid_groups:
        items_added = simulate_packing_with_initial_state(group, initial_state_string, item_to_add_size,
                                                          max_total_items)
        if items_added > best_result['items_placed']:
            best_result = {'items_placed': items_added, 'group_str': group['str_repr']}
    return best_result


def get_all_installed_boards_from_bbu(conn: Connection, site_name: str) -> dict:
    """从BBU配置表中获取指定基站所有已安装的板卡及其槽位号。"""
    installed_boards = {}
    try:
        # 使用 BBUConfig.SLOT
        slot_columns = [f"`{sc.BBUConfig.SLOT.format(i=i)}`" for i in sc.BBUConfig.SLOT_NUMBERS] # <--- 修改

        # **使用 BBUConfig.TABLE_NAME 和 BBUConfig.SITE_NAME**
        query = text(
            f"SELECT {', '.join(slot_columns)} FROM `{sc.BBUConfig.TABLE_NAME}` WHERE `{sc.BBUConfig.SITE_NAME}` = :site_name")
        result = conn.execute(query, {'site_name': site_name}).fetchone()
        if result:
            for i, board_name in enumerate(result):
                if board_name and str(board_name).strip():
                    installed_boards[sc.BBUConfig.SLOT_NUMBERS[i]] = board_name # <--- 修改
    except Exception as e:
        print(f"  - ⚠️  [带宽检查] 查询 '{site_name}' BBU槽位信息时出错: {e}", file=sys.stderr)
    return installed_boards


def get_site_cell_data(conn: Connection, site_name: str):
    """获取指定基站的小区配置数据，包括小区名称、下行带宽和BBP端口信息。"""

    # RRUConfig.RRU_NAME ('RRU Name') 作为源列
    RRU_CELL_NAME_COL = sc.RRUConfig.RRU_NAME
    # ColumnNames.COL_CELL_NAME_IN_NRCELL ('CellName') 作为 AS 别名和 JOIN 列
    NR_CELL_NAME_COL = sc.ColumnNames.COL_CELL_NAME_IN_NRCELL

    try:
        # 使用 p.`{RRU_CELL_NAME_COL}` 代替 p.`RRUName`
        query = text(f"""
            SELECT
                p.`{RRU_CELL_NAME_COL}` AS {NR_CELL_NAME_COL},
                IFNULL(r.`{sc.ColumnNames.COL_DL_BANDWIDTH}`, '40MHz') AS {sc.ColumnNames.COL_DL_BANDWIDTH},
                p.`{sc.RRUConfig.BBP_PORT}`
            FROM
                `{sc.RRUConfig.TABLE_NAME}` AS p
            LEFT JOIN
                `{sc.NRCellConfig.TABLE_NAME}` AS r
                ON p.`{sc.RRUConfig.SITE_NAME}` = r.`{sc.RRUConfig.SITE_NAME}`
                AND p.`{RRU_CELL_NAME_COL}` = r.`{NR_CELL_NAME_COL}`
            WHERE
                p.`{sc.RRUConfig.SITE_NAME}` = :site_name
                AND p.`{sc.RRUConfig.BBP_PORT}` IS NOT NULL  /* 确保 NULL 关键字是完整的 */
        """)
        result = conn.execute(query, {'site_name': site_name})
        return result.mappings().all()
    except Exception as e:
        print(f"  - ⚠️  [带宽检查] 查询 '{site_name}' 小区数据时出错: {e}", file=sys.stderr)
        return []


def find_bandwidths_for_tr(df: pd.DataFrame, board_name: str, tr_val: int):
    """在板卡能力表中查找特定板卡型号和TR值所支持的带宽组合。"""
    cleaned_board_name = clean_board_name(board_name)
    if df is None or not cleaned_board_name: return []

    # 假设 COL_TYPE_OF_BOARD 已修正为 TYPE_OF_BOARD (大写)
    filtered_df = df[df[sc.ColumnNames.COL_TYPE_OF_BOARD] == cleaned_board_name]
    if filtered_df.empty: return []
    bw_strings = set()
    g1_match = filtered_df[
        (filtered_df[sc.ColumnNames.COL_NL1] == 'N') & (filtered_df[sc.ColumnNames.COL_T1] == tr_val) & (
                filtered_df[sc.ColumnNames.COL_R1] == tr_val)]
    for _, row in g1_match.iterrows():
        left, right = row[sc.ColumnNames.COL_BANDWIDTH1_LEFT], row[sc.ColumnNames.COL_BANDWIDTH1_RIGHT]
        if pd.notna(left): bw_strings.add(f"{int(left)}*{int(right)}" if pd.notna(right) else str(int(left)))
    g2_match = filtered_df[
        (filtered_df[sc.ColumnNames.COL_NL2] == 'N') & (filtered_df[sc.ColumnNames.COL_T2] == tr_val) & (
                filtered_df[sc.ColumnNames.COL_R2] == tr_val)]
    for _, row in g2_match.iterrows():
        left, right = row[sc.ColumnNames.COL_BANDWIDTH2_LEFT], row[sc.ColumnNames.COL_BANDWIDTH2_RIGHT]
        if pd.notna(left): bw_strings.add(f"{int(left)}*{int(right)}" if pd.notna(right) else str(int(left)))
    return sorted(list(bw_strings))


def _parse_bandwidth(bw_str: str) -> int:
    """从带宽字符串（如 '40MHz'）中提取数值。"""
    if not isinstance(bw_str, str): return 0
    match = re.search(r'\d+', bw_str)
    return int(match.group(0)) if match else 0


def _parse_slot(port_str: str):
    """从BBP端口字符串（如 'CN-0-A-2-UBBPd6'）中解析出槽位号。"""
    if not isinstance(port_str, str): return None
    parts = port_str.split('-')
    if len(parts) >= 4 and parts[2].isdigit():
        return int(parts[2])
    return None


def _process_and_summarize_data(cell_data: list):
    """处理小区数据，按槽位号汇总每个槽位上各带宽小区的数量。"""
    slot_summary = defaultdict(lambda: {'bw_counts': Counter()})
    for cell in cell_data:
        # 使用 ColumnNames
        bandwidth = _parse_bandwidth(cell.get(sc.ColumnNames.COL_DL_BANDWIDTH))
        # 🚨 修正：使用 RRUConfig.BBP_PORT
        slot = _parse_slot(cell.get(sc.RRUConfig.BBP_PORT))
        if bandwidth > 0 and slot is not None:
            slot_summary[slot]['bw_counts'][bandwidth] += 1
    return dict(slot_summary)


def _format_bandwidth_expression(bw_counts: dict) -> str:
    """将带宽计数器格式化为表达式字符串，例如 '2*40+1*100'。"""
    if not bw_counts: return ""
    return "+".join([f"{count}*{bw}" for bw, count in sorted(bw_counts.items())])


def calculate_site_bandwidth_capacity(conn: Connection, board_capabilities_df: pd.DataFrame, site_name: str,
                                      tr_type_str: str) -> dict:
    """
    计算一个基站中每块基带板在满足特定TR需求下，还能额外支持的小区数量。
    该函数考虑了板卡腾挪的可能性。
    """
    tr_value_match = re.search(r'\d+', str(tr_type_str))
    if not tr_value_match: return {}
    tr_value = int(tr_value_match.group(0))

    site_cell_data = get_site_cell_data(conn, site_name)
    composition_summary = _process_and_summarize_data(site_cell_data)
    all_installed_boards = get_all_installed_boards_from_bbu(conn, site_name)

    for slot, board_name in all_installed_boards.items():
        if slot not in composition_summary:
            composition_summary[slot] = {'board_name': board_name, 'bw_counts': Counter()}
        else:
            composition_summary[slot]['board_name'] = board_name

    if not composition_summary: return {}

    baseline_remaining_capacities = {}
    for slot, data in sorted(composition_summary.items()):
        board_name_raw = data.get('board_name')
        initial_state_str = _format_bandwidth_expression(data['bw_counts'])
        max_items = get_board_optical_ports(board_name_raw)
        if not max_items:
            baseline_remaining_capacities[slot] = 0
            continue
        box_groups = find_bandwidths_for_tr(board_capabilities_df, board_name_raw, tr_value) or DEFAULT_BOX_GROUP
        result = calculate_best_group_for_expansion(box_groups, initial_state_str, ITEM_TO_ADD_SIZE, max_items)
        baseline_remaining_capacities[slot] = result.get('items_placed', 0)

    final_potential_capacities = {}
    for slot_to_check, data in sorted(composition_summary.items()):
        cells_on_board = sum(data['bw_counts'].values())
        if cells_on_board == 0:
            final_potential_capacities[slot_to_check] = baseline_remaining_capacities.get(slot_to_check, 0)
            continue
        site_absorption_capacity = sum(
            cap for slot, cap in baseline_remaining_capacities.items() if slot != slot_to_check)
        if site_absorption_capacity >= cells_on_board:
            board_name_raw = data.get('board_name')
            max_items = get_board_optical_ports(board_name_raw)
            box_groups = find_bandwidths_for_tr(board_capabilities_df, board_name_raw, tr_value) or DEFAULT_BOX_GROUP
            max_capacity_result = calculate_best_group_for_expansion(box_groups, "", ITEM_TO_ADD_SIZE, max_items)
            final_potential_capacities[slot_to_check] = max_capacity_result.get('items_placed', 0)
        else:
            final_potential_capacities[slot_to_check] = baseline_remaining_capacities.get(slot_to_check, 0)

    return final_potential_capacities


# ==============================================================================
# 3. 小区容量乘数计算函数 (逻辑已按要求更新为“取最大值”)
# ==============================================================================

@st.cache_data(ttl=3600)
def _get_site_cell_config(_db_connectable, site_name: str) -> pd.DataFrame:
    """
    (内部函数) 查询并缓存指定基站的小区配置原始数据。
    关联 ltecell 表以获取 SectorEqmNum。
    """
    # 定义列名和表名
    nr_site_name_col = sc.NRCellConfig.SITE_NAME
    lte_site_name_col = sc.LTECellConfig.SITE_NAME
    nr_cell_name_col = sc.ColumnNames.COL_CELL_NAME_IN_NRCELL
    lte_cell_name_col = sc.ColumnNames.COL_CELL_NAME_IN_LTECELL
    col_sector_eqm_num = sc.ColumnNames.COL_SECTOR_EQM_NUM

    # 完整查询，选择所有计算所需的列
    query = f"""
    SELECT 
        nr.*, /* 引入 NRCellConfig 的所有列 */
        lte.`{col_sector_eqm_num}`  /* 仅从 LTE 表引入 SectorEqmNum */
    FROM 
        `{sc.NRCellConfig.TABLE_NAME}` AS nr
    LEFT JOIN
        `{sc.LTECellConfig.TABLE_NAME}` AS lte 
        ON TRIM(nr.`{nr_site_name_col}`) = TRIM(lte.`{lte_site_name_col}`) 
        AND TRIM(nr.`{nr_cell_name_col}`) = TRIM(lte.`{lte_cell_name_col}`)
    WHERE 
        nr.`{nr_site_name_col}` = %(site_name)s
    """
    try:
        df = pd.read_sql(query, _db_connectable, params={"site_name": site_name})
        df.to_csv("111.csv")
        # 关键步骤：在计算前填充 SectorEqmNum 的 NULL 值，确保数据完整性
        if col_sector_eqm_num in df.columns:
            df[col_sector_eqm_num] = df[col_sector_eqm_num].fillna('1')
        return df
    except Exception as e:
        st.warning(f"查询基站 {site_name} 的小区配置失败: {e}")
        return pd.DataFrame()


def _calculate_cell_multipliers(cell_df: pd.DataFrame) -> pd.DataFrame:
    """
    (内部函数) 根据小区配置 DataFrame 计算每个小区的三个独立容量乘数，
    并计算最终的行总乘数。此函数逻辑保持不变。
    """
    if cell_df.empty:
        return cell_df

    df = cell_df.copy()

    # --- 定义列名 ---
    col_networking_mode = sc.ColumnNames.COL_NR_DU_CELL_NETWORKING_MODE
    col_trp_id = sc.ColumnNames.COL_SECTOR_EQM_ID
    col_sector_eqm = sc.ColumnNames.COL_SECTOR_EQM_NUM

    # --- 确保计算所需的列存在，若不存在则填充默认值 ---
    for col in [col_networking_mode, col_trp_id, col_sector_eqm]:
        if col not in df.columns:
            df[col] = None

    # --- 向量化计算每个小区的乘数 ---
    df['multiplier_hyper_cell'] = df[col_networking_mode].apply(
        lambda x: 2 if isinstance(x, str) and 'HYPER_CELL' in x.upper() else 1
    )
    df['multiplier_trp'] = df[col_trp_id].apply(
        lambda x: len(str(x).split(';')) if pd.notna(x) and str(x).strip() else 1
    )
    df['multiplier_sector_eqm'] = pd.to_numeric(
        df[col_sector_eqm], errors='coerce'
    ).fillna(1).astype(int)
    df['total_multiplier'] = df['multiplier_hyper_cell'] * df['multiplier_trp'] * df['multiplier_sector_eqm']
    return df


def get_max_capacity_multiplier_for_site(_db_connectable, site_name: str, band: str) -> float:
    """
    【已按要求更新】计算一个基站特定频段下所有小区的【最大】容量乘数。
    该函数现在返回所有小区总乘数中的最大值，以反映站点的最高容量潜力。
    """
    # 1. 获取基站所有小区的原始配置
    cell_df = _get_site_cell_config(_db_connectable, site_name)

    if cell_df.empty:
        return 1.0

    # 2. 根据频段筛选小区
    numeric_band_part = ''.join(filter(str.isdigit, band.replace('.', '')))

    if numeric_band_part:
        filtered_df = cell_df[
            cell_df[sc.NRCellConfig.COL_FREQUENCY_BAND].astype(str).str.contains(numeric_band_part, na=False)
        ]
    else:
        filtered_df = cell_df

    if filtered_df.empty:
        # 如果该频段下没有小区，则认为最大乘数为1
        return 1.0

    # 3. 调用函数计算每个小区的乘数
    df_with_multipliers = _calculate_cell_multipliers(filtered_df)
    df_with_multipliers.to_csv("111.csv", index=False, encoding='utf-8-sig')

    if 'total_multiplier' in df_with_multipliers.columns and not df_with_multipliers.empty:
        max_multiplier = df_with_multipliers['total_multiplier'].max()
        return float(max_multiplier) if pd.notna(max_multiplier) else 1.0

    return 1.0