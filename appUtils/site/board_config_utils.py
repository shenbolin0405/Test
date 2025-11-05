# utils/board_config_utils.py

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine
from typing import Dict, Any
import re

# 导入 schema 配置
from appUtils.site import schema_config as sc


def clean_board_name(raw_name: Any) -> str:
    if isinstance(raw_name, str):
        return raw_name.split('(')[0].strip().lower()
    return str(raw_name).strip().lower() if raw_name is not None else ""


def _parse_optical_ports(raw_value: Any, default_ports: int = 6) -> int:
    if pd.isna(raw_value):
        return default_ports
    if isinstance(raw_value, (int, float)):
        return int(raw_value) if raw_value > 0 else default_ports
    value_str = str(raw_value)
    match = re.search(r'\d+', value_str)
    if match:
        num = int(match.group(0))
        return num if num > 0 else default_ports
    return default_ports


BOARD_CONFIG_CACHE: Dict[str, Any] = {}


def load_board_configs_to_cache(engine: Engine) -> pd.DataFrame:
    global BOARD_CONFIG_CACHE
    print("🚀 开始加载板卡配置...")
    df_board_capabilities = pd.DataFrame()

    # 使用 BoardInfo 和 BasebandCapabilitiesLegacy 类属性
    try:
        with engine.connect() as conn:
            # 使用 BasebandCapabilitiesLegacy 和 ColumnNames
            query_ports = text(
                f"SELECT `{sc.ColumnNames.COL_BOARD_NAME}`, `{sc.ColumnNames.COL_OPTICAL_PORTS}` FROM `{sc.BasebandCapabilitiesLegacy.TABLE_NAME}`")
            df_ports = pd.read_sql(query_ports, conn)

            # 使用 BoardInfo
            query_capabilities = text(f"SELECT * FROM `{sc.BoardInfo.TABLE_NAME}`")
            df_board_capabilities = pd.read_sql(query_capabilities, conn)

            if not BOARD_CONFIG_CACHE:
                for _, row in df_ports.iterrows():
                    # 使用 ColumnNames
                    board_name = clean_board_name(row[sc.ColumnNames.COL_BOARD_NAME])
                    if board_name:
                        ports = _parse_optical_ports(row[sc.ColumnNames.COL_OPTICAL_PORTS])
                        BOARD_CONFIG_CACHE[board_name] = {'optical_ports': ports}

                for _, row in df_board_capabilities.iterrows():
                    # 使用 ColumnNames
                    board_type = clean_board_name(row[sc.ColumnNames.COL_TYPE_OF_BOARD])
                    if board_type:
                        if board_type not in BOARD_CONFIG_CACHE:
                            BOARD_CONFIG_CACHE[board_type] = {}
                        if 'optical_ports' not in BOARD_CONFIG_CACHE[board_type]:
                            BOARD_CONFIG_CACHE[board_type]['optical_ports'] = 6

                        antenna_types = set()
                        # 使用 ColumnNames
                        if pd.notna(row[sc.ColumnNames.COL_T1]): antenna_types.add(int(row[sc.ColumnNames.COL_T1]))
                        if pd.notna(row[sc.ColumnNames.COL_T2]): antenna_types.add(int(row[sc.ColumnNames.COL_T2]))

                        BOARD_CONFIG_CACHE[board_type]['antenna_type'] = antenna_types if antenna_types else None
                        BOARD_CONFIG_CACHE[board_type]['band'] = "3.5G"

            # 使用 ColumnNames
            if sc.ColumnNames.COL_TYPE_OF_BOARD in df_board_capabilities.columns:
                df_board_capabilities[sc.ColumnNames.COL_TYPE_OF_BOARD] = df_board_capabilities[
                    sc.ColumnNames.COL_TYPE_OF_BOARD].apply(
                    clean_board_name)

        print(f"✅ 全局缓存加载完成，共 {len(BOARD_CONFIG_CACHE)} 条记录。")
        print(f"✅ 板卡能力DataFrame加载完成，共 {len(df_board_capabilities)} 条记录，将返回给调用者。")
        return df_board_capabilities

    except Exception as e:
        print(f"❌ 加载板卡配置失败：{e}")
        return df_board_capabilities


def get_board_config(board_type: str) -> Dict[str, Any]:
    cleaned_name = clean_board_name(board_type)
    if not cleaned_name:
        return {"band": "3.5G", "antenna_type": None, "optical_ports": 6}
    board_data = BOARD_CONFIG_CACHE.get(cleaned_name, {})
    return {
        "band": board_data.get("band", "3.5G"),
        "antenna_type": board_data.get("antenna_type"),
        "optical_ports": board_data.get("optical_ports", 6)
    }


def get_board_optical_ports(board_type: str) -> int:
    cleaned_name = clean_board_name(board_type)
    if not cleaned_name:
        return 6
    board_data = BOARD_CONFIG_CACHE.get(cleaned_name, {})
    return board_data.get('optical_ports', 6)