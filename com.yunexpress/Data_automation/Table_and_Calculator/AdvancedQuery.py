# -*- coding: utf-8 -*-
# @Author: Bluewindsspecs
# @Email : Bluewindsspecs@gmail.com

"""
@file:AdvancedQuery.py
@author:Bluewindsspecs
@time:2024/12/20 $ {TIME}
"""

from QueryMethod import NebulaSearchQuery
from Table_and_Calculator import TableProcess as Tp
import datetime
from Table_and_Calculator import TimeCalculator
import pandas as pd
from PrintLoadingCircle import PrintLoadingCircle
import time


class AdvancedQuery:

    def __init__(self):
        self.forecast_order_query = NebulaSearchQuery.NebulaSearchQuery()
        self.time_calculator = TimeCalculator.TimeCalculator()
        self.loading = PrintLoadingCircle.PrintLoadingCircle()

    def export_express_order(self) -> pd.DataFrame:
        # 新版接口已直接返回订单状态、客户代码、产品名称、渠道名称，无需再查询辅助信息
        # 首次使用先登录，避免账号密码输入被加载动画打乱
        self.forecast_order_query.auth.get_token()
        self.loading.start("开始订单查询>>")
        print("\n开始订单查询")
        time_end = str(datetime.datetime.now()).split('.')[0]
        time_end = self.time_calculator.calculate(time_end)
        # 只导出当天 00:00 到现在的标快数据
        today_start = datetime.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        time_start = self.time_calculator.calculate(str(today_start).split('.')[0])
        page_size = 1000  # 新版接口单页最大 1000
        page_index = 0
        total_table = pd.DataFrame()
        while True:
            total_order_query = self.forecast_order_query.forecast_order_management_query(
                search_type="other",
                date_start=time_start,
                date_end=time_end,
                page_index=page_index,
                each_page_max=page_size
            )
            fetched_count = page_size * page_index + len(total_order_query.response_table)
            self.loading.update_text(
                f"开始订单查询>>{fetched_count}/{total_order_query.response_total_size}")
            total_table = pd.concat([total_table, total_order_query.response_table], ignore_index=True)
            total_count = total_order_query.response_total_size
            if fetched_count >= total_count or len(total_order_query.response_table) == 0:
                break
            page_index += 1
        express_order_table = total_table
        if express_order_table.empty:
            self.loading.stop()
            print("该时间段无订单")
            return express_order_table
        express_order_table["运单状态"] = express_order_table["order_status"]
        express_order_table["客户代码"] = express_order_table["customer_id"]
        express_order_table["产品名称"] = express_order_table["product_code"]
        express_order_table = express_order_table[express_order_table["remark"] == ""]
        express_order_table = express_order_table[express_order_table["运单状态"].isin(["已收货", "已预报"])]
        express_order_table["客户代码"] = express_order_table["客户代码"].fillna("A")
        express_order_table = express_order_table[~express_order_table["客户代码"].str.contains("F")]
        express_order_table = self.express_order_filter(express_order_table)
        # 同一运单号可能被多条筛选规则重复匹配，按运单号去重
        express_order_table = express_order_table.drop_duplicates(
            subset=["shipper_hawbcode"]).reset_index(drop=True)

        Tp.TableProcess.write_existing_excel_with_time_head("标快导出", express_order_table, "Sheet")
        self.loading.stop()
        order_list = express_order_table["shipper_hawbcode"].dropna().astype(str).drop_duplicates().tolist()
        print(f"\n筛选后标快订单：{len(order_list)} 单，开始导出")
        self.export_forecast_order_management_list(order_list, date_start=time_start, date_end=time_end)
        self.loading.stop()
        print("查询完毕")
        print("标快订单如下>>")
        for shipper_hawbcode in order_list:
            print(shipper_hawbcode)
        print("标快订单如上>>")
        return express_order_table

    def express_order_filter(self, original_table) -> pd.DataFrame:
        return_table = pd.DataFrame()
        filter_table = Tp.TableProcess.read_resource_excel("标快筛选.xlsx", "Sheet1")
        filter_table = filter_table.fillna("None")
        if "channel_name" in original_table.columns:
            # 新版接口直接返回渠道中文名
            original_table["渠道名称"] = original_table["channel_name"]
        else:
            channel_table = self.forecast_order_query.channel_list_query()
            channel_table = channel_table[["server_channel_code", "server_channel_cnname"]]
            channel_table_dict = channel_table.set_index("server_channel_code")["server_channel_cnname"].to_dict()
            original_table["渠道名称"] = original_table["formal_code"].map(channel_table_dict)
        original_table = original_table.fillna({"产品名称": "None"})
        original_table = original_table.fillna({"渠道名称": "None"})
        for index, row in filter_table.iterrows():
            mid_table = original_table
            for series_id in range(filter_table.shape[1]):
                filter_value = filter_table.iloc[index, series_id]
                column_name = filter_table.columns[series_id]
                if filter_value != "None":
                    mid_table = mid_table[mid_table[column_name].str.contains(filter_value)]
                else:
                    pass
            return_table = pd.concat([return_table, mid_table], ignore_index=True)
        return return_table

    def export_forecast_order_management_list(
            self, order_list: list, date_start: int = None, date_end: int = None) -> dict:
        export_table = pd.DataFrame()
        task_dict = {}
        export_list = [order_list[i:i + 5000] for i in range(0, len(order_list), 5000)]
        self.loading.start("开始导出数据请求")
        for index, each_list in enumerate(export_list):
            # 新版导出接口不返回任务ID，提交前先记录已有任务，提交后按新任务匹配
            before_table = self.forecast_order_query.oms_download_center_query()
            before_ids = set(before_table["task_id"].tolist()) if not before_table.empty else set()
            response = self.forecast_order_query.forecast_order_management_query(
                search_type="order_list", order_list=each_list,
                date_start=date_start or 0, date_end=date_end or 0)
            self.forecast_order_query.forecast_order_management_export(
                task_id="", total_count=len(each_list), task_type="E_Prediction_PredictionOrder",
                parm_dict=response.forecast_order_management_export_json
            )
            print(f"\n第{index + 1}/{len(export_list)}批导出请求完毕")
            self.loading.update_text(f"正在等待系统处理导出请求 {index + 1}/{len(export_list)}")
            start_wait = time.time()
            while True:
                if time.time() - start_wait > 600:
                    self.loading.stop()
                    raise TimeoutError("导出超时，请重新运行")
                url_table = self.forecast_order_query.oms_download_center_query()
                if url_table.empty:
                    time.sleep(2)
                    continue
                new_table = url_table[~url_table["task_id"].isin(before_ids)]
                new_table = new_table[new_table["task_type"] == "E_Prediction_PredictionOrder"]
                # 优先匹配当前登录用户创建的任务；匹配不到时再退回按任务类型+数量匹配
                if "create_name" in new_table.columns:
                    owner = new_table["create_name"].fillna("").astype(str)
                    name = str(self.forecast_order_query.user_name or "")
                    uid = str(self.forecast_order_query.user_id or "")
                    owner_mask = owner.str.contains(name, regex=False) | owner.str.contains(uid, regex=False)
                    if owner_mask.any():
                        new_table = new_table[owner_mask]
                count_series = pd.to_numeric(new_table["total_count"], errors="coerce")
                new_table = new_table[count_series == len(each_list)]
                if new_table.empty:
                    time.sleep(2)
                    continue
                row = new_table.iloc[0]
                remark = str(row.get("remark"))
                if remark == "处理成功":
                    task_dict[str(row.get("task_id"))] = {
                        "url": row.get("download_url"),
                        "count": len(each_list)
                    }
                    break
                elif remark not in ("处理中", "", "None", "nan"):
                    self.loading.stop()
                    print("\n<<<<导出错误，请重新运行>>>>\n")
                    raise ValueError(remark)
                time.sleep(2)
        self.loading.update_text("正在下载文件")
        table_file_name_list = []
        for task in task_dict.values():
            url = task["url"]
            table_file_name = Tp.TableProcess.generate_filename_time_head() + "标快原版导出待合并.xlsx"
            table_file_name = Tp.TableProcess.output_folder() + table_file_name
            table_file_name_list.append(table_file_name)
            self.forecast_order_query.download_file(url=url, file_name_with_suffix=table_file_name)
        for table_file_name in table_file_name_list:
            table_to_merge = pd.read_excel(table_file_name, dtype=str)
            export_table = pd.concat([export_table, table_to_merge], ignore_index=True)
        if not export_table.empty and "运单号" in export_table.columns:
            raw_count = len(export_table)
            wanted = [str(code) for code in order_list]
            wanted_set = set(wanted)
            export_table["运单号"] = export_table["运单号"].astype(str)
            # 兜底：服务端可能按时间范围多导出，这里只保留本次请求的标快单号
            export_table = export_table[export_table["运单号"].isin(wanted_set)]
            export_table = export_table.drop_duplicates(subset=["运单号"])
            missing = wanted_set - set(export_table["运单号"])
            print(f"\n导出文件原始 {raw_count} 行，按请求单号过滤后 {len(export_table)} 行，缺失 {len(missing)} 单")
        Tp.TableProcess.write_existing_excel_with_time_head("标快原版", export_table, "Sheet")
        self.loading.stop()
        print("\n导出完毕")
        return task_dict

    def export_auto_channel_change_history(self):
        merge_table = pd.DataFrame()
        date_time = input("输入导出时间（2024-01-01）>>")
        date_time = date_time + " 23:59:59"
        day: int = int(input("输入需要导出的天数（从导出时间向前计算）>>"))
        self.loading.start("开始导出")
        date_time = self.time_calculator.calculate(date_time)
        twenty_four_hours = 60*60*24
        for i in range(day):
            time_end = date_time-(twenty_four_hours*i)
            time_start = date_time-(twenty_four_hours*(i+1))
            self.loading.update_text(f"正在导出{i+1}/{day}")
            table = self.forecast_order_query.forecast_order_management_channel_change_history_query(
                time_start=time_start, time_end=time_end
            )
            time_end = self.time_calculator.revers_calculation(time_end)
            time_end = time_end.replace(":", "_")
            time_start = self.time_calculator.revers_calculation(time_start)
            time_start = time_start.replace(":", "_")
            Tp.TableProcess.write_existing_excel_with_time_head(
                f"自动转渠道数据待合并{time_end}-{time_start}", table, "Sheet")
            merge_table = pd.concat([merge_table, table], ignore_index=True)
        date_time_end = date_time
        date_time_start = date_time - (twenty_four_hours*day)
        date_time_end = self.time_calculator.revers_calculation(date_time_end)
        date_time_end = date_time_end.replace(":", "_")
        date_time_start = self.time_calculator.revers_calculation(date_time_start)
        date_time_start = date_time_start.replace(":", "_")

        merge_table = self.final_processing_of_the_auto_channel_change_form(merge_table)
        Tp.TableProcess.write_existing_excel_with_time_head(
            f"自动转渠道数据导出{date_time_end}-{date_time_start}", merge_table, "Sheet")
        print("\n导出完成")
        self.loading.stop()

    def final_processing_of_the_auto_channel_change_form(self, table: pd.DataFrame):
        table = table.rename(columns={
            "customer_hawbcode": "订单号",
            "sever_hawbcode": "跟踪号",
            "state_name": "操作状态",
            "createon_name": "时间戳",
            "ochannel_name": "原渠道名称",
            "nchannel_name": "新渠道名称",
            "code": "运单号",
            "type": "类型",
            "ochannel": "原渠道代码",
            "nchannel": "新渠道代码",
            "createon": "ID",
            "remark": "备注",
            "createby_name": "修改人",
            "inparameter": "入参",
            "state": "状态",
            "outparameter": "返参"
        })
        table["修改时间"] = table["时间戳"].str.slice(0,19)
        table["修改时间"] = table["修改时间"].str.replace("T", " ")
        new_table = table[[
            "操作状态","订单号","运单号",
            "跟踪号","原渠道代码","原渠道名称",
            "新渠道代码","新渠道名称","修改人","修改时间","备注","入参","返参"]]
        new_table["修改时间"] = pd.to_datetime(new_table["修改时间"])
        return new_table

def test():
    query = AdvancedQuery()
    time_calculator = TimeCalculator.TimeCalculator()
    osm_query = NebulaSearchQuery.NebulaSearchQuery()
    query.export_auto_channel_change_history()



def filter_express_test():
    query = AdvancedQuery()
    query.export_express_order()





