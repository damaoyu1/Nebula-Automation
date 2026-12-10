# -*- coding: utf-8 -*-
# @Author: Bluewindsspecs
# @Email : Bluewindsspecs@gmail.com

"""
@file:Nebula_Search_Query.py
@author:Bluewindsspecs
@time:2024/12/9 $ {TIME}
"""

from Table_and_Calculator import TableProcess as Tp
import json
import time
from QueryMethod import Proxy, ResponseData as Data, NebulaAuth
import requests
import pandas as pd
import uuid
import datetime
from Table_and_Calculator import TimeCalculator


class NebulaSearchQuery:

    def __init__(self):
        self.__read_json()
        self.user_name = self.json_file['user_info']['user_name']
        self.user_id = self.json_file['user_info']['user_id']
        self.proxy = Proxy.Proxy.get_proxy()
        self.time_calculate = TimeCalculator.TimeCalculator()
        self._staff_name_cache: dict = {}
        # 新版接口登录（首次使用才需要输入账号密码）
        self.auth = NebulaAuth.NebulaAuth.instance()
        self.auth.default_username = self.user_id or ""

    def __read_json(self):
        # 读取查询需要的头文件
        json_file = Tp.TableProcess.resource_folder() + "query_data.json"
        with open(json_file, "r", encoding='utf-8') as f:
            self.json_file = json.load(f)

    def __post_query(self, url, headers, query_json) -> requests.Response:
        if self.proxy is None:
            response = requests.post(
                url, headers=headers, json=query_json
            )
        else:
            response = requests.post(
                url, headers=headers, json=query_json, proxies=self.proxy, verify=False
            )
        return response

    @staticmethod
    def __seconds_to_iso(seconds: int) -> str:
        if not seconds:
            return "2000-01-01T00:00:00Z"
        return datetime.datetime.fromtimestamp(
            int(seconds), datetime.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def __parse_utc_time(value) -> datetime.datetime:
        """把秒数/本地时间字符串统一转成 UTC datetime"""
        if isinstance(value, datetime.datetime):
            if value.tzinfo is None:
                local = value.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=8)))
                return local.astimezone(datetime.timezone.utc)
            return value.astimezone(datetime.timezone.utc)
        text = str(value).replace(" ", "T")
        if not text.endswith("Z"):
            text += "Z"
        return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc)

    @staticmethod
    def __utc_to_local_str(value) -> str:
        """把接口返回的 UTC 时间（2026-12-08T16:02:08Z）转成本地时间字符串"""
        if value is None or value == "":
            return ""
        text = str(value)
        try:
            time_ = datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
            time_ = time_.replace(tzinfo=datetime.timezone.utc) + datetime.timedelta(hours=8)
            return time_.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return text

    @staticmethod
    def __normalize_forecast_order_table(table: pd.DataFrame) -> pd.DataFrame:
        """把新版接口的帕斯卡命名转换成旧代码使用的下划线字段"""
        if table.empty:
            return table
        sources = {
            "shipper_hawbcode": ["ShipperHawbcode"],
            "order_id": ["OrderId"],
            "customer_code": ["CustomerCode"],
            "customer_hawbcode": ["CustomerHawbcode"],
            "customer_id": ["CustomerCode", "CustomerHawbcode"],
            "order_status": ["OrderStatusName", "OrderStatus"],
            "product_code": ["ProductName", "ProductCode"],
            "formal_code": ["ChannelCode"],
            "channel_name": ["ChannelName", "ChannelCode"],
            "country_code": ["CountryCode"],
            "remark": ["Remark"],
            "ops_note": ["OpsNote"],
        }
        for target, candidates in sources.items():
            for candidate in candidates:
                if candidate in table.columns:
                    table[target] = table[candidate]
                    break
            else:
                table[target] = ""
        if "IsInProblemPieceName" in table.columns:
            table["IsInProblemPiece"] = table["IsInProblemPieceName"].map(
                {"True": "1", "False": "0"}).fillna("0")
        else:
            table["IsInProblemPiece"] = "0"
        if "ServerHawbcode" in table.columns:
            table["server_hawbcode"] = table["ServerHawbcode"]
        table["remark"] = table["remark"].fillna("")
        return table

    def forecast_order_management_query(
            self, search_type: str, order_list: list = None, country: str = None,
            date_start: int = 0, date_end: int = 0, channel_name: str = None, customer_code: str = None,
            page_index: int = 0, each_page_max: int = 1000
    ) -> Data.ResponseData:
        # 预报订单管理查询（新版 GetPreOrderPageList）
        """
        :param search_type: order_list, other
        :param order_list: list 运单号列表
        :param country: 国家二字节码（新版接口暂不支持，保留参数兼容）
        :param date_start: 秒数 需要使用 TimeCalculator
        :param date_end: 秒数 需要使用 TimeCalculator end 是比较近的时间
        :param channel_name: 渠道代码（新版接口暂不支持，保留参数兼容）
        :param customer_code: 客户代码（新版接口暂不支持，保留参数兼容）
        :param page_index: 搜索结果的第几页，从0开始计数
        :param each_page_max: 每页返回的结果行数，新版接口最大 1000
        :return: ResponseData 一个数据集合实例
        """
        query_id = str(uuid.uuid4())
        response_data = Data.ResponseData(query_id)
        if order_list is None:
            response_data.query_type = 'forecast_order_management_query_other'
        else:
            response_data.query_type = 'forecast_order_management_query_order_list'

        response_data.set_forecast_order_management_query(
            country, date_start, date_end, channel_name, customer_code, order_list
        )
        payload = {
            "Codes": order_list if order_list else [],
            "StartDate": self.__seconds_to_iso(date_start),
            "EndDate": self.__seconds_to_iso(date_end) if date_end else datetime.datetime.now(
                datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "Count": each_page_max,
            "StartIndex": page_index * each_page_max,
        }
        try:
            query = self.auth.request("POST", "/PreOrder/GetPreOrderPageList", payload)
            result = query.json()
            items = result.get("InnerList") or []
            table = pd.DataFrame(items, dtype=str)
            response_data.response_table = self.__normalize_forecast_order_table(table)
            response_data.response_json_message = result.get("Message", "") or ""
            response_data.response_total_size = int(result.get("TotalCount", 0) or 0)
        except Exception:
            # 不静默吞掉登录/网络错误，否则会被误判为“该时间段无订单”
            raise
        return response_data

    def forecast_order_management_export(self,
        task_id: str, total_count: int, task_type: str, parm_dict: dict
    ) -> dict:
        """
        :param task_id: 保留参数，新版接口由服务端生成任务ID
        :param total_count: 导出数据的行数
        :param task_type: 导出类型（E_Prediction_PredictionOrder 预报订单管理）
        :param parm_dict: 新版导出 Query 参数 {"Codes": [], "StartDate": "", "EndDate": ""}
        :return: 返回申请下载结果
        """
        export_type = 9  # 预报订单管理
        payload = {
            "ExportType": export_type,
            "Query": parm_dict,
            "Count": total_count,
            "Zone": {"TimeZone": 28800},
        }
        query = self.auth.request("POST", "/PreOrder/BatchExportData", payload)
        return query.json()

    def oms_download_center_query(self) -> pd.DataFrame:
        """
        无需参数，调用此函数即发送查询
        :return: 返回OMS下载中心的查询结果（新版 DownLoadCenter/Query），返回值为pd表格
        """
        now = datetime.datetime.now(datetime.timezone.utc)
        payload = {
            "StartDate": (now - datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "EndDate": (now + datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "TaskStatus": 4,
            "TaskType": "",
            "Count": 100,
            "StartIndex": 0,
        }
        response = self.auth.request("POST", "/DownLoadCenter/Query", payload, timeout=60)
        items = response.json().get("InnerList") or []
        table = pd.DataFrame(items, dtype=str)
        if table.empty:
            return pd.DataFrame(columns=[
                "task_id", "task_batch", "task_type", "total_count",
                "task_status", "download_url", "remark", "create_name", "create_date"])
        rename = {
            "TaskId": "task_id", "TaskBatch": "task_batch", "TaskType": "task_type",
            "TotalCount": "total_count", "TaskStatus": "task_status",
            "DownloadUrl": "download_url", "Remark": "remark",
            "CreateName": "create_name", "CreateDate": "create_date",
        }
        table = table.rename(columns={k: v for k, v in rename.items() if k in table.columns})
        return table

    def online_order_export(
            self, order_list: list, start_time: datetime.datetime, end_time: datetime.datetime,
            poll_timeout: int = 600, poll_interval: int = 5
    ) -> str:
        """
        网上订单批量导出（新版 Order/BatchExport，ExportType=3）
        :param order_list: 运单号列表
        :param start_time: 查询开始时间（本地时间）
        :param end_time: 查询结束时间（本地时间）
        :return: 导出文件的下载链接
        """
        column_key_list = [
            "salesman_name", "customer_service_name", "order_status", "source_code", "audit_status",
            "customer_code", "real_customercode", "customer_hawbcode", "shipper_hawbcode", "sever_hawbcode",
            "product_name", "country_name", "intercept_status", "intercept_note", "last_intercept_remark",
            "Interceptor_name", "order_pieces", "order_weight", "createon", "checkinon", "checkouton",
            "vat_number", "eori_number", "barcodes", "ioss_code", "is_ytioss", "is_customerdeclare",
            "is_tariff_prepaid", "addr_type", "sender_company",
        ]
        before = self.oms_download_center_query()
        before_ids = pd.to_numeric(before["task_id"], errors="coerce").dropna()
        max_task_id = int(before_ids.max()) if not before_ids.empty else 0
        payload = {
            "ExportType": 3,
            "Query": {
                "CodeList": order_list,
                "OrderStatus": "",
                "IsHistorycode": False,
                "TimeType": 0,
                "StartDate": start_time.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "EndDate": end_time.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            "Count": len(order_list),
            "ColumnKeyList": column_key_list,
            "Zone": {"TimeZone": 28800},
        }
        query = self.auth.request("POST", "/Order/BatchExport", payload)
        result = query.json()
        if not result.get("Result", False):
            raise RuntimeError(f"网上订单导出提交失败：{result}")
        deadline = time.time() + poll_timeout
        while time.time() < deadline:
            table = self.oms_download_center_query()
            if not table.empty:
                task_ids = pd.to_numeric(table["task_id"], errors="coerce")
                total_counts = pd.to_numeric(table["total_count"], errors="coerce")
                candidates = table[
                    (table["task_type"] == "E_Online_OrderWeight")
                    & (total_counts <= len(order_list))
                    & (total_counts > 0)
                    & (task_ids > max_task_id)
                ].copy()
                candidates["_task_id_num"] = pd.to_numeric(candidates["task_id"], errors="coerce")
                candidates = candidates.sort_values("_task_id_num", ascending=False)
                for _, row in candidates.iterrows():
                    if row["remark"] == "处理成功" and row["download_url"]:
                        return row["download_url"]
                    if row["remark"] not in ("处理中", "处理成功", ""):
                        raise RuntimeError(f"网上订单导出失败：{row['remark']}")
            time.sleep(poll_interval)
        raise TimeoutError("网上订单导出超时，请稍后重试")

    def forecast_order_management_pre_info_product(self) -> dict:
        """
        :return: 返回产品代码对应产中文品名称的字典，无需参数
        """
        json_file = (Tp.TableProcess.resource_folder() + "\\export param\\" +
                            "forecast_order_management_pre_info_query.json")
        json_file = Tp.TableProcess.read_json_file(json_file)
        query_json = json_file['json_for_product']
        headers = json_file['headers']
        url = json_file['url']
        response = self.__post_query(url, headers, query_json)
        table = json.loads(response.json()["Entity"]["result"])
        table = pd.DataFrame(table["_source"], dtype=str)
        table = table[["product_code", "product_cnname"]]
        product_dict = table.set_index("product_code")["product_cnname"].to_dict()
        return product_dict

    def forecast_order_management_pre_info_order_status(self) -> dict:
        """
        :return: 返回订单状态，已预报，已收货等，返回一个状态码字典
        """
        json_file = (Tp.TableProcess.resource_folder() + "\\export param\\" +
                     "forecast_order_management_pre_info_query.json")
        json_file = Tp.TableProcess.read_json_file(json_file)
        query_json = json_file['json_for_order_status']
        headers = json_file['headers']
        url = json_file['url']
        response = self.__post_query(url, headers, query_json)
        return response.json()["Entity"]

    def load_customer_id_table(self) -> dict:
        """
        :return: 返回客户ID对应客户代码的字典
        """
        json_file = (Tp.TableProcess.resource_folder() + "\\export param\\" +
                     "forecast_order_management_pre_info_customer_id.json")
        json_file = Tp.TableProcess.read_json_file(json_file)
        table = pd.DataFrame(json_file["CustomerList"], dtype=str)
        table = table[["CustomerID", "CustomerCode"]]
        customer_dict = table.set_index("CustomerID")["CustomerCode"].to_dict()
        return customer_dict

    def download_file(self, url, file_name_with_suffix):
        # 新版下载链接无需 token，直接下载
        response = requests.get(url, stream=True, verify=False, timeout=120)
        response.raise_for_status()
        with open(file_name_with_suffix, 'wb') as f:
            for chunk in response.iter_content(chunk_size=16384):
                if chunk: f.write(chunk)

    def _get_staff_name_dict(self) -> dict:
        """获取员工ID到姓名的映射，结果缓存，避免反复查询"""
        if self._staff_name_cache:
            return self._staff_name_cache
        json_file = self.json_file["staff_id_query"]
        query_json = json.loads(json.dumps(json_file["json_"]))
        headers = dict(json_file["headers"])
        headers["X-Client-UserName"] = self.user_id or ""
        url = json_file["url"]
        page_index = 1
        total_pages = 1
        page_size = query_json["Item"].get("pageSize", 20000)
        all_rows: list = []
        while page_index <= total_pages:
            query_json["Item"]["pageIndex"] = page_index
            query_json["Item"]["pageSize"] = page_size
            response = self.__post_query(url, headers, query_json)
            item = response.json().get("Item", {}) or {}
            all_rows.extend(item.get("List", []) or [])
            total_pages = item.get("TotalPages", total_pages) or total_pages
            page_index += 1
        self._staff_name_cache = {
            str(row.get("st_id")): row.get("st_name", "") for row in all_rows
        }
        return self._staff_name_cache

    def forecast_order_management_channel_change_history_query(
            self, time_start: int = 0, time_end: int = 0) -> pd.DataFrame:
        """
        自动转渠道记录查询（新版 PreOrder/GetPreChannelRecordList）
        只返回系统自动修改（OMSV2）的记录，字段和旧版保持一致
        :param time_start: 渠道修改时间，需要TimeCalculator转换为int
        :param time_end: 渠道修改时间，需要TimeCalculator转换为int end为比较大的时间
        :return: 返回修改记录表格 pd.Dataframe，字段名与旧版保持一致
        """
        if isinstance(time_start, (int, float)):
            start_dt = datetime.datetime.fromtimestamp(int(time_start), datetime.timezone.utc)
            end_dt = datetime.datetime.fromtimestamp(int(time_end), datetime.timezone.utc)
        else:
            start_dt = self.__parse_utc_time(time_start)
            end_dt = self.__parse_utc_time(time_end)

        def iso(time_: datetime.datetime) -> str:
            return time_.strftime("%Y-%m-%dT%H:%M:%SZ")

        def query_page(start_: datetime.datetime, end_: datetime.datetime,
                       start_index: int, count: int) -> dict:
            payload = {
                "Codes": [],
                "StartTime": iso(start_),
                "EndTime": iso(end_),
                "StartIndex": start_index,
                "Count": count,
            }
            response = self.auth.request(
                "POST", "/PreOrder/GetPreChannelRecordList", payload, timeout=120)
            return response.json()

        def fetch_window(start_: datetime.datetime, end_: datetime.datetime) -> list:
            # ES 的 from + size 上限是 10000，超过就按时间对半拆
            first = query_page(start_, end_, 0, 20)
            total_count = int(first.get("TotalCount", 0) or 0)
            if total_count == 0:
                return []
            if total_count > 10000:
                span = end_ - start_
                if span <= datetime.timedelta(hours=1):
                    print(f"警告：{iso(start_)}~{iso(end_)} 超过 1 万条，只取前 1 万条")
                    total_count = 10000
                else:
                    mid = start_ + span / 2
                    left_end = mid - datetime.timedelta(seconds=1)
                    if left_end < start_:
                        left_end = start_
                    return fetch_window(start_, left_end) + fetch_window(mid, end_)

            rows: list = list(first.get("InnerList") or [])
            start_index = len(rows)
            while start_index < total_count:
                count = min(2000, total_count - start_index, 10000 - start_index)
                if count <= 0:
                    break
                page = query_page(start_, end_, start_index, count)
                items = page.get("InnerList") or []
                if not items:
                    break
                rows.extend(items)
                start_index += len(items)
            return rows

        all_rows = fetch_window(start_dt, end_dt)
        table = pd.DataFrame(all_rows, dtype=str)
        if table.empty:
            return table
        table = table.drop_duplicates()

        def column(name: str) -> pd.Series:
            if name in table.columns:
                return table[name]
            return pd.Series([""] * len(table), index=table.index, dtype=str)

        status = column("Status")
        table["code"] = column("ShipperHawbcode")
        table["customer_hawbcode"] = column("CustomerHawbcode")
        table["sever_hawbcode"] = column("SeverHawbcode")
        table["ochannel"] = column("ChannelCode")
        table["ochannel_name"] = column("ChannelCodeName")
        table["nchannel"] = column("NewChannelCode")
        table["nchannel_name"] = column("NewChannelCodeName")
        table["createby_name"] = column("UpdateByName")
        table["state_name"] = status.map({"1": "成功", "0": "失败"}).fillna(status)
        table["createon_name"] = column("UpdateDate").map(self.__utc_to_local_str)
        table["remark"] = column("Remark").fillna("")
        table["inparameter"] = column("InParameter").fillna("")
        table["outparameter"] = column("OutParameter").fillna("")
        table["state"] = status
        table["createon"] = ""
        table["type"] = ""
        return table

    def channel_modification_records_query(self,
        start_time: str, end_time: str, create_id: str, page_index: int, page_size: int) -> dict:
        """
        :param start_time: 搜索记录的起始时间 2025-04-02 00:00:00
        :param end_time: 搜索记录的结束时间 2025-04-18 23:59:59
        :param create_id: 转渠道的人员ID，需要单独搜索，需要字符串
        :param page_index: 当前页数
        :param page_size: 每页单量
        :return: 搜索返回的json文件，字典格式
        """
        query_json: dict = self.json_file['channel_change_query']['json_']
        query_json['Item']['start_time'] = start_time
        query_json['Item']['end_time'] = end_time
        query_json['Item']['create_id'] = create_id
        query_json['Item']['pageIndex'] = page_index
        query_json['Item']['pageSize'] = page_size
        url = self.json_file['channel_change_query']['url']
        headers = self.json_file['channel_change_query']['headers']
        response = self.__post_query(url, headers, query_json)
        return response.json()

    def worker_id_search_query(self, work_no: str):
        """
        :param work_no: 员工工号 ZT24502 或 zt24502
        :return:
        """
        work_no = work_no.upper()
        query_json: dict = self.json_file['worker_id_query']['json_']
        query_json['Item']['st_name'] = work_no
        url = self.json_file['worker_id_query']['url']
        headers = self.json_file['worker_id_query']['headers']
        response = self.__post_query(url, headers, query_json)

        return response.json()

    def channel_list_query(self) -> pd.DataFrame:
        """
        :return: 返回渠道ID表格
        """
        query_json: dict = self.json_file['channel_list_query']['json_']
        url = self.json_file['channel_list_query']['url']
        headers = self.json_file['channel_list_query']['headers']
        response = self.__post_query(url, headers, query_json)
        table = pd.DataFrame(response.json()['Item'])
        return table

    def change_order_channel(self, order_id, worker_id, channel_change_to_id, note: str):
        """
        :param note: 备注信息
        :param order_id: 运单号
        :param worker_id: 操作人员id
        :param channel_change_to_id: 要转去的渠道id
        :return: 返回修改结果json
        """
        query_json: dict = self.json_file['change_channel_upload']['json_']
        query_json["Item"]["ScanOrder"] = order_id
        query_json["Item"]["ServerChannelId"] = channel_change_to_id
        query_json["Item"]["OperatorId"] = worker_id
        query_json["Item"]["Note"] = note
        time = str(datetime.datetime.now()).split(".")[0]
        query_json["Item"]["OperatorTime"] = time
        url = self.json_file['change_channel_upload']['url']
        headers = self.json_file['change_channel_upload']['headers']
        response = self.__post_query(url, headers, query_json)
        return response.json()



def test():
    test_query = NebulaSearchQuery()
    calculate = TimeCalculator.TimeCalculator()
    time_ = str(datetime.datetime.now()).split('.')[0]
    time_end = calculate.calculate(time_)
    time_start = time_end - 86400
    response = test_query.forecast_order_management_query(search_type="other", date_start=time_start, date_end=time_end)
    Tp.TableProcess.write_existing_excel_with_time_head("test", response.response_table, "Sheet")
    order_status = test_query.forecast_order_management_pre_info_order_status()
    customer_id = test_query.load_customer_id_table()
    Tp.TableProcess.write_existing_excel_with_time_head("customer_id", customer_id, "Sheet")
    print(order_status["R"])
    print(response)


def channel_modification_records_test():
    test_query = NebulaSearchQuery()
    calculate = TimeCalculator.TimeCalculator()
    response = test_query.channel_modification_records_query(
        '2025-04-02 00:00:00', '2025-04-18 23:59:59', '210762', 1, 50)
    print(response)


def worker_id_search_query_test():
    test_query = NebulaSearchQuery()
    response = test_query.worker_id_search_query("zt24502")
    print(response)


def channel_list_test():
    test_query = NebulaSearchQuery()
    response = test_query.channel_list_query()
    Tp.TableProcess.write_existing_excel_with_time_head("channel_id", response, "Sheet")
    print(response)

def change_order_channel_test():
    test_query = NebulaSearchQuery()
    response = test_query.change_order_channel(1,1,1,"1")
    print(response)











