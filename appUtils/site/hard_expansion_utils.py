# utils/hard_expansion_utils.py

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine
from collections import defaultdict
import traceback

from appUtils.site.site_config_utils import check_port_availability
from appUtils.site.board_config_utils import get_board_config, get_board_optical_ports, clean_board_name
from appUtils.site import schema_config as sc


def find_all_available_boards_in_network(engine: Engine, port_cache: dict) -> pd.DataFrame:
    all_boards_final_pool = []

    try:
        with engine.connect() as conn:
            # <--- 修改：移除了本地的 slot_numbers 定义
            # 使用 BBUConfig.SLOT
            slot_columns = [f"`{sc.BBUConfig.SLOT.format(i=i)}`" for i in sc.BBUConfig.SLOT_NUMBERS] # <--- 修改

            # 修复：使用 BBUConfig.TABLE_NAME 和 BBUConfig.SITE_NAME (已覆盖为 'Site Name')
            query = text(
                f"SELECT `{sc.BBUConfig.SITE_NAME}` as site_name, {', '.join(slot_columns)} FROM `{sc.BBUConfig.TABLE_NAME}`")
            df_bbu = pd.read_sql(query, conn)

        sites_boards_map = defaultdict(list)
        for _, row in df_bbu.iterrows():
            # 确保这里使用别名 'site_name'
            site_name = row['site_name']
            for slot_num in sc.BBUConfig.SLOT_NUMBERS: # <--- 修改
                # 使用 BBUConfig.SLOT
                board_type = row[f'{sc.BBUConfig.SLOT.format(i=slot_num)}']
                if board_type and str(board_type).strip():
                    sites_boards_map[site_name].append({'notch': str(slot_num), 'board_type': board_type})

        for site_name, boards_in_site in sites_boards_map.items():
            board_statuses = []
            total_site_remaining_ports = 0

            for board in boards_in_site:
                total_ports = get_board_optical_ports(board['board_type'])
                p_info = check_port_availability(site_name, board['notch'], total_ports, port_cache)

                status = board.copy()
                status.update(p_info)
                status['total_ports'] = total_ports
                board_statuses.append(status)
                total_site_remaining_ports += status["remaining_ports"]

            for board in board_statuses:
                availability_type = None
                is_potentially_available = False

                if board['remaining_ports'] > 0:
                    availability_type = "天然可用"
                elif board['used'] > 0:
                    if (total_site_remaining_ports - board['remaining_ports']) >= board['used']:
                        availability_type = "潜力可用"
                        is_potentially_available = True

                if availability_type:
                    raw_board_type = board['board_type']
                    cleaned_board_type = clean_board_name(raw_board_type)

                    b_cfg = get_board_config(cleaned_board_type)
                    a_list = b_cfg.get("antenna_type") or []

                    tr_type_str = ", ".join(map(str, sorted(list(set(a_list))))) or "N/A"
                    max_tr_val = max(a_list) if a_list else 0
                    tr_type_exact = f"{max_tr_val}TR" if max_tr_val > 0 else 'Any'

                    final_remaining_ports = board['total_ports'] if is_potentially_available else board[
                        'remaining_ports']

                    all_boards_final_pool.append({
                        "site_name": site_name,
                        "notch": board['notch'],
                        "board_type": raw_board_type,
                        "actual_antenna_type": tr_type_str,
                        "tr_type_exact": tr_type_exact,
                        "band": b_cfg.get("band", "未知"),
                        "total_ports": board['total_ports'],
                        "remaining_ports": final_remaining_ports
                    })
        return pd.DataFrame(all_boards_final_pool)

    except Exception as e:
        print(f"构建板卡资源池失败：{e}")
        traceback.print_exc()
        return pd.DataFrame()


def get_boards_in_sites(site_name: str, engine: Engine, port_cache: dict) -> dict:
    site_summary = {"total_ports": 0, "used_ports": 0, "remaining_ports": 0, "boards_count": 0}

    try:
        with engine.connect() as conn:
            # <--- 修改：移除了本地的 slot_numbers 定义
            # 使用 BBUConfig.SLOT
            slot_columns = [f"`{sc.BBUConfig.SLOT.format(i=i)}`" for i in sc.BBUConfig.SLOT_NUMBERS] # <--- 修改

            # 修复：使用 BBUConfig.TABLE_NAME 和 BBUConfig.SITE_NAME
            query = text(
                f"SELECT {', '.join(slot_columns)} FROM `{sc.BBUConfig.TABLE_NAME}` WHERE `{sc.BBUConfig.SITE_NAME}` = :site_name")
            result = conn.execute(query, {'site_name': site_name}).fetchone()

            if result:
                for i, board_type_raw in enumerate(result):
                    if board_type_raw and str(board_type_raw).strip():
                        notch = str(sc.BBUConfig.SLOT_NUMBERS[i]) # <--- 修改
                        total_ports = get_board_optical_ports(board_type_raw)
                        p_info = check_port_availability(site_name, notch, total_ports, port_cache)

                        site_summary["total_ports"] += p_info["total"]
                        site_summary["used_ports"] += p_info["used"]
                        site_summary["remaining_ports"] += p_info["remaining_ports"]
                        site_summary["boards_count"] += 1
        return site_summary
    except Exception as e:
        print(f"获取基站 {site_name} 板卡信息时出错: {e}")
        return None


def display_results_summary(boards_df: pd.DataFrame):
    if boards_df.empty:
        return
    print("\n===== 有效备选方案摘要 =====")
    rem_ports = boards_df["remaining_ports"].sum()
    print(f"在备选方案中，共找到 {len(boards_df)} 个有效板卡 (总计剩余端口: {rem_ports})")
    for i, row in boards_df.head(5).iterrows():
        print(
            f"{i + 1}. 基站: {row['site_name']:<15} | 槽位: {row['notch']:<2} | 板卡: {row['board_type']:<15} "
            f"| TR: {row.get('actual_antenna_type', 'N/A'):<5} | 剩 {row['remaining_ports']}/{row['total_ports']} 口"
        )