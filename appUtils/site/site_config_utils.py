# utils/site_config_utils.py

import pandas as pd
import re
from sqlalchemy import text, create_engine
from sqlalchemy.engine import Engine
from typing import Dict, List, Tuple
from collections import defaultdict
import toml
from appUtils.site import schema_config as sc


def get_db_config() -> Dict:
    try:
        secret = toml.load('secrets.toml')
        return {
            "host": secret["DB_HOST"],
            "user": secret["DB_USER"],
            "password": secret["DB_PASSWORD"],
            "database": secret["DB_NAME"],
            "port": secret["DB_PORT"],
            "charset": "utf8mb4"
        }
    except (FileNotFoundError, KeyError) as e:
        print(f"提示: 读取本地 `secrets.toml` 失败: {e}。在Streamlit部署环境中，应使用st.secrets。")
        return {}


def get_db_engine():
    # ... (get_db_engine 函数保持不变)
    db_config = get_db_config()
    if not db_config:
        try:
            secret = toml.load('../../secrets.toml')
            db_config = {
                "host": secret["DB_HOST"],
                "user": secret["DB_USER"],
                "password": secret["DB_PASSWORD"],
                "database": secret["DB_NAME"],
                "port": secret["DB_PORT"]
            }
        except (FileNotFoundError, KeyError):
            print(f"❌ 在任何标准位置都找不到 `secrets.toml` 文件。")
            return None
    try:
        db_url = (
            f"mysql+mysqlconnector://{db_config['user']}:{db_config['password']}@"
            f"{db_config['host']}:{db_config['port']}/{db_config['database']}"
        )
        engine = create_engine(db_url, pool_recycle=3600)
        with engine.connect():
            pass
        return engine
    except Exception as e:
        print(f"❌ 创建数据库引擎失败: {e}")
        return None


# --- 端口可用性检查 ---
def preload_all_port_data(engine) -> Dict:
    print("  - 正在预加载全网端口占用数据...")
    port_cache = defaultdict(set)
    # 使用 RRUConfig 类属性
    query = text(
        f"SELECT `{sc.RRUConfig.SITE_NAME}`, `{sc.RRUConfig.BBP_PORT}` FROM `{sc.RRUConfig.TABLE_NAME}` WHERE `{sc.RRUConfig.BBP_PORT}` IS NOT NULL")

    try:
        with engine.connect() as conn:
            df = pd.read_sql(query, conn)

        for _, row in df.iterrows():
            parts = str(row[sc.RRUConfig.BBP_PORT]).split('-')
            if len(parts) >= 4 and parts[2].isdigit() and parts[3].isdigit():
                site_name, notch, port = row[sc.RRUConfig.SITE_NAME], parts[2], int(parts[3])
                if 0 <= port <= 5:
                    key = (site_name, notch)
                    port_cache[key].add(port)

        print(f"    ✅ 成功预加载 {len(df)} 条端口记录，构建了 {len(port_cache)} 个槽位的缓存。")
        return dict(port_cache)
    except Exception as e:
        print(f"    ❌ 预加载端口数据时出错: {e}")
        return {}


def check_port_availability(site_name: str, notch: str, total_ports: int, port_cache: Dict) -> Dict:
    # ... (check_port_availability 函数保持不变)
    key = (site_name, str(notch))
    used_ports_set = port_cache.get(key, set())
    used_count = len(used_ports_set)
    remaining_count = total_ports - used_count
    has_port_info = key in port_cache
    return {
        "has_port_info": has_port_info,
        "remaining_ports": remaining_count,
        "used": used_count,
        "used_ports": sorted(list(used_ports_set)),
        "total": total_ports
    }


# --- TR类型与频段提取函数 ---
def extract_max_tr_value(rru_module: str) -> int:
    # ... (extract_max_tr_value 函数保持不变)
    if not rru_module or pd.isna(rru_module):
        return 0
    tr_matches = re.findall(r'\b(\d+)T\d*R\b', str(rru_module), re.IGNORECASE)
    if not tr_matches:
        return 0
    return max([int(tr) for tr in tr_matches])


def map_tr_to_standard(max_tr: int) -> str:
    if max_tr <= 0: return "Unknown"
    if max_tr <= 8: return "8TR"
    if max_tr <= 32: return "32TR"
    return "64TR"


def get_station_config(engine) -> Dict:
    # 使用 SiteConfig 类属性
    query = text(f"""
    SELECT `{sc.SiteConfig.SITE_NAME}`, `{sc.SiteConfig.FREQ_BAND_LIST}`, `{sc.SiteConfig.RRU_MODULES}` 
    FROM `{sc.SiteConfig.TABLE_NAME}` 
    WHERE `{sc.SiteConfig.FREQ_BAND_LIST}` LIKE '%N3500%' OR `{sc.SiteConfig.FREQ_BAND_LIST}` LIKE '%N2100%'
    """)
    try:
        with engine.connect() as conn:
            df = pd.read_sql(query, conn)
        print(f"获取到 {len(df)} 条基站配置记录")
    except Exception as e:
        print(f"查询基站配置信息时出错: {e}")
        return {}

    station_config = {}
    for _, row in df.iterrows():
        # 使用 SiteConfig 类属性
        max_tr = extract_max_tr_value(row[sc.SiteConfig.RRU_MODULES])
        band = "Unknown"
        if pd.notna(row[sc.SiteConfig.FREQ_BAND_LIST]):
            band_upper = row[sc.SiteConfig.FREQ_BAND_LIST].upper()
            if 'N3500' in band_upper:
                band = '3.5G'
            elif 'N2100' in band_upper or 'LN2100' in band_upper:
                band = '2.1G'
        station_config[row[sc.SiteConfig.SITE_NAME]] = {
            'tr_type': map_tr_to_standard(max_tr),
            'tr_type_exact': f"{max_tr}TR" if max_tr > 0 else "Unknown",
            'band': band
        }
    return station_config


# --- ESN 与基站映射函数 ---
def load_esn_site_mapping(_engine: Engine) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
    print("  - 正在预加载 ESN 与基站的映射关系...")
    try:
        # 修复：使用 BBUConfig.TABLE_NAME, BBUConfig.SITE_NAME ('Site Name') 和 BBUConfig.ESN (继承 BaseTable, 假设未被覆盖)
        query = (f"SELECT `{sc.BBUConfig.SITE_NAME}`, `{sc.BBUConfig.ESN}` FROM `{sc.BBUConfig.TABLE_NAME}` "
                 f"WHERE `{sc.BBUConfig.ESN}` IS NOT NULL AND `{sc.BBUConfig.ESN}` != ''")
        df = pd.read_sql(query, _engine)

        df.rename(columns={sc.BBUConfig.SITE_NAME: sc.BaseTable.SITE_NAME,
                           sc.BBUConfig.ESN: sc.BaseTable.ESN}, inplace=True)

        df[sc.BaseTable.SITE_NAME] = df[sc.BaseTable.SITE_NAME].str.strip()
        df[sc.BaseTable.ESN] = df[sc.BaseTable.ESN].str.strip()
        df.dropna(subset=[sc.BaseTable.SITE_NAME, sc.BaseTable.ESN], inplace=True)

        esn_to_sites_map = df.groupby(sc.BaseTable.ESN)[sc.BaseTable.SITE_NAME].apply(list).to_dict()
        site_to_esn_map = df.set_index(sc.BaseTable.SITE_NAME)[sc.BaseTable.ESN].to_dict()

        print(f"    ✅ 成功加载 {len(site_to_esn_map)} 个基站与 {len(esn_to_sites_map)} 个ESN的映射。")
        return esn_to_sites_map, site_to_esn_map
    except Exception as e:
        # 使用 BBUConfig.TABLE_NAME
        print(f"    ❌ 从表 {sc.BBUConfig.TABLE_NAME} 加载ESN映射时出错: {e}")
        return {}, {}