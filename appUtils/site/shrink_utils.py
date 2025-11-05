# utils/shrink_utils.py

from sqlalchemy import text
from sqlalchemy.engine import Connection
from typing import List, Dict, Any

# 引用同级目录下的其他工具函数和配置
from appUtils.site.site_config_utils import check_port_availability
from appUtils.site.board_config_utils import get_board_optical_ports, get_board_config
from appUtils.site import schema_config as sc


def _get_boards_from_db(site_name: str, conn: Connection) -> List[Dict[str, str]]:
    """从数据库查询指定基站的所有已安装板卡及其槽位号。"""
    # <--- 修改：移除了本地的 slot_numbers 定义

    # 使用 BBUConfig.SLOT
    slot_columns = [f"`{sc.BBUConfig.SLOT.format(i=i)}`" for i in sc.BBUConfig.SLOT_NUMBERS] # <--- 修改

    # **使用 BBUConfig.TABLE_NAME 和 BBUConfig.SITE_NAME**
    query = text(
        f"SELECT {', '.join(slot_columns)} FROM `{sc.BBUConfig.TABLE_NAME}` WHERE `{sc.BBUConfig.SITE_NAME}` = :site_name"
    )
    result = conn.execute(query, {'site_name': site_name}).fetchone()

    if not result:
        return []

    boards_in_site = []
    for i, board_type in enumerate(result):
        if board_type and str(board_type).strip():
            boards_in_site.append({
                'site_name': site_name,  # 增加板卡所属的基站名
                'notch': str(sc.BBUConfig.SLOT_NUMBERS[i]), # <--- 修改
                'board_type': str(board_type).strip()
            })
    return boards_in_site


def _get_board_statuses(boards: List[Dict[str, str]], port_cache: dict) -> List[Dict[str, Any]]:
    """使用端口和配置信息丰富板卡数据。"""
    board_statuses = []
    for board in boards:
        total_ports = get_board_optical_ports(board['board_type'])
        port_info = check_port_availability(board['site_name'], board['notch'], total_ports, port_cache)
        board_config = get_board_config(board['board_type']) or {}

        status = {
            "site_name": board['site_name'],
            "notch": board['notch'],
            "board_type": board['board_type'],
            "used_ports": len(port_info["used_ports"]),
            "remaining_ports": port_info["remaining_ports"],
            "band": board_config.get("band", "未知"),
        }
        board_statuses.append(status)
    return board_statuses


def _format_suggestion(board_to_check: Dict[str, Any], destinations: List[Dict[str, Any]]) -> str:
    """格式化优化建议的文本。"""
    transfer_load = board_to_check['used_ports']
    sorted_destinations = sorted(destinations, key=lambda x: x['remaining_ports'], reverse=True)
    # 在建议中同时显示目标板卡所在的基站和槽位
    plan_details = [f"{d['site_name']}槽位{d['notch']}({d['remaining_ports']}个)" for d in sorted_destinations]
    return f"需将{board_to_check['site_name']}槽位{board_to_check['notch']}的{transfer_load}个小区迁移至: {' '.join(plan_details)}"


def _find_optimization_opportunities(board_statuses: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """在整个站址的板卡资源池中分析并发现优化机会。"""
    optimization_results = []

    for board_to_check in board_statuses:
        # 准备输出结果的基础模板
        result_template = {
            sc.OutputColumns.OUTPUT_COL_SITE_NAME: board_to_check['site_name'],
            sc.OutputColumns.OUTPUT_COL_NOTCH: board_to_check['notch'],
            sc.OutputColumns.OUTPUT_COL_BOARD_MODEL: board_to_check['board_type'],
        }

        # 情况一：板卡完全空闲
        if board_to_check['used_ports'] == 0:
            result_template[sc.OutputColumns.OUTPUT_COL_AVAILABILITY_TYPE] = "完全空闲"
            result_template[sc.OutputColumns.OUTPUT_COL_OPTIMIZATION_SUGGESTION] = "无需操作，可直接拆除或复用"
            optimization_results.append(result_template)
            continue

        # 情况二：板卡可能通过迁移小区来优化
        candidate_band = board_to_check['band']
        if candidate_band == "未知":
            continue

        # 查找能接收小区的目标板卡
        # 核心修正点：增加了两个条件，使优化建议更符合逻辑
        potential_destinations = [
            dest_board for dest_board in board_statuses
            if
            (dest_board['site_name'], dest_board['notch']) != (board_to_check['site_name'], board_to_check['notch']) and
            dest_board['band'] == candidate_band and
            dest_board['remaining_ports'] > 0 and
            dest_board['used_ports'] > 0 and  # 1. 目标板卡必须是正在使用的
            board_to_check['used_ports'] < dest_board['used_ports']  # 2. 只将小区从负载轻的板卡合并到负载重的板卡
        ]

        absorption_capacity = sum(d['remaining_ports'] for d in potential_destinations)

        if absorption_capacity >= board_to_check['used_ports']:
            result_template[sc.OutputColumns.OUTPUT_COL_AVAILABILITY_TYPE] = "优化后可用"
            result_template[sc.OutputColumns.OUTPUT_COL_OPTIMIZATION_SUGGESTION] = _format_suggestion(
                board_to_check, potential_destinations
            )
            optimization_results.append(result_template)

    return optimization_results


def analyze_optimization_for_sites(site_names: List[str], conn: Connection, port_cache: dict) -> List[Dict[str, Any]]:
    """
    对一个站址（包含一个或多个基站）进行整体优化潜力分析。
    """
    try:
        # 步骤一：获取站址内所有基站的所有板卡
        all_boards_in_esn = []
        for site_name in site_names:
            all_boards_in_esn.extend(_get_boards_from_db(site_name, conn))

        if not all_boards_in_esn:
            return []

        # 步骤二：获取所有板卡的状态（端口、频段等）
        board_statuses = _get_board_statuses(all_boards_in_esn, port_cache)

        # 步骤三：在整个站址的资源池中寻找优化机会
        return _find_optimization_opportunities(board_statuses)

    except Exception as e:
        print(f"分析站址 {', '.join(site_names)} 的优化潜力时出错: {e}")
        return []