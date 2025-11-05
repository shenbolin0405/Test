# utils/site/schema_config.py
"""
数据库表名和列名的中央配置文件
所有与数据库 schema 相关的名称都应在此定义，以便于统一管理和修改。
使用类来封装每个表的配置，以提高代码的可读性和可维护性。
"""


# ==============================================================================
# 通用列名常量 (用于结果输出或不属于任何特定表的通用名称)
# ==============================================================================
class ColumnNames:

    COL_RRU_NAME = 'RRUName'  # 保持此通用名称，但 RRUConfig 将覆盖它
    COL_CELL_NAME_IN_NRCELL = 'CellName'
    COL_DL_BANDWIDTH = 'DlBandwidth'
    COL_FREQUENCY_BAND = 'FreqBand'
    COL_NR_DU_CELL_NETWORKING_MODE = 'NrDuCellNetworkingMode'
    COL_SECTOR_EQM_ID = 'NrDuCellTrpId'
    COL_SECTOR_EQM_NUM = 'SectorEqmNum'
    COL_CELL_NAME_IN_LTECELL = 'CellName'

    # 基带板能力表 & board 表列名
    COL_BOARD_NAME = 'board_name'
    COL_OPTICAL_PORTS = 'optical_ports'
    COL_TYPE_OF_BOARD = 'type_of_board'
    COL_T1 = 'T1'
    COL_T2 = 'T2'
    COL_R1 = 'R1'
    COL_R2 = 'R2'
    COL_NL1 = 'NL1'
    COL_NL2 = 'NL2'
    COL_BANDWIDTH1_LEFT = 'bandwidth1_left'
    COL_BANDWIDTH1_RIGHT = 'bandwidth1_right'
    COL_BANDWIDTH2_LEFT = 'bandwidth2_left'
    COL_BANDWIDTH2_RIGHT = 'bandwidth2_right'


# ==============================================================================
# 结果输出列名 (Output Column Names for Reports/DataFrames)
# ==============================================================================
class OutputColumns:
    OUTPUT_COL_SITE_NAME = "基站名称"
    OUTPUT_COL_NOTCH = "槽位号"
    OUTPUT_COL_BOARD_MODEL = "板卡型号"
    OUTPUT_COL_AVAILABILITY_TYPE = "可用类型"
    OUTPUT_COL_OPTIMIZATION_SUGGESTION = "优化建议"
    OUTPUT_COL_BAND = "频段"
    OUTPUT_COL_TR_TYPE_MAPPED = "TR类型(映射)"
    OUTPUT_COL_TR_TYPE_EXACT = "TR类型(精确)"
    OUTPUT_COL_MAX_RLC_TRAFFIC = "最大RLC流量(GB)"
    OUTPUT_COL_MAX_PRB_UTIL = "最大PRB利用率(%)"
    OUTPUT_COL_MAX_USERS = "最大用户数"
    OUTPUT_COL_WEEKDAY_MEET_DAYS = "工作日满足天数"
    OUTPUT_COL_WEEKEND_MEET_DAYS = "周末满足天数"
    OUTPUT_COL_NEEDS_EXPANSION = "是否需扩容"


# ==============================================================================
# 表定义基类 (Base Table Definition)
# ==============================================================================
class BaseTable:
    # 默认通用列名 (使用 CamelCase 命名法，假设这是默认的 schema 风格)
    SITE_NAME = 'SiteName'
    ESN = 'ESN'
    DATE = 'date'  # 原始默认值为 'date'


# ==============================================================================
# 数据库表名和列名配置 (Table Config Classes)
# ==============================================================================

class BBUConfig(BaseTable):
    """BBU 配置表 (t_huawei_nms_config_bbu)"""
    # 数据库表名
    TABLE_NAME = 'customizedanalysis_202508270341_河南联通_bbu'

    # 列名覆盖 (对应旧的 COL_SITE_NAME_BBU 和 COL_DATE_BBU)
    SITE_NAME = 'Site Name'  # <-- 覆盖 BaseTable 的默认值
    DATE = 'Data Date'  # <-- 覆盖 BaseTable 的默认值

    # BBU 表特有列
    SLOT = 'SLOT{i}'
    SLOT_NUMBERS = list(range(6))


class RRUConfig(BaseTable):
    """RRU 配置表 (t_nms_huawei_config_rru)"""
    # 表名已修正
    TABLE_NAME = 'customizedanalysis_202508270341_河南联通_rru'

    # 修正：覆盖 SITE_NAME 和 DATE 属性
    SITE_NAME = 'Site Name'
    DATE = 'Data Date'

    # RRU 表特有列名
    BBP_PORT = 'BBP Port'  # 🚨 修正：使用带空格的列名
    RRU_NAME = 'RRU Name'  # 对应表中的 'RRU Name'

    # 继承了 BaseTable 的 ESN


class NRCellConfig(BaseTable):
    """NR 小区配置表 (t_nms_huawei_config_nrcell)"""
    # 表名已修正
    TABLE_NAME = 'customizedanalysis_202508270341_河南联通_nr_cell'

    # 列名已修正
    SITE_NAME = 'Site Name'
    DATE = 'Data_Date'
    COL_FREQUENCY_BAND = 'Band'

    # 继承了 BaseTable 的 ESN


class LTECellConfig(BaseTable):
    """LTE 小区配置表 (t_nms_huawei_config_ltecell)"""
    # 修正表名，包含空格
    TABLE_NAME = 'customizedanalysis_202508270341_河南联通_lte cell'

    # 修正：覆盖 SITE_NAME 和 DATE 属性
    SITE_NAME = 'Site Name'
    DATE = 'Data Date'


class SiteConfig(BaseTable):
    """站点配置表 (t_huawei_nms_config_site)"""
    TABLE_NAME = 't_nms_huawei_config_site'
    # 站点特有列
    FREQ_BAND_LIST = 'FreqBandList'
    RRU_MODULES = 'RRUModules'


class BasebandCapabilitiesLegacy(BaseTable):
    """基带板能力表 (旧)"""
    TABLE_NAME = 'ai_bbu_capabilities'


class BoardInfo(BaseTable):
    """板卡（通用）信息表"""
    TABLE_NAME = 'board'


class Perf5GLoad(BaseTable):
    """5G性能负载表"""
    TABLE_NAME = 't_nms_perf_5g_load_new_nms_cell'
    # 性能表特有列
    BASE_STATION_NAME = 'baseStationName'
    DL_PRB_UTIL = 'downlinkPrbAverageUtilization'
    AVG_USER_COUNT = 'averageUserCount'
    RLC_TRAFFIC_GB = 'rlcDataServiceTotalTrafficGb'
