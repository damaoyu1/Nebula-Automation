# -*- coding: utf-8 -*-
# @Author: Bluewindsspecs
# @Email : Bluewindsspecs@gmail.com

"""
@file:ResponseData.py
@author:Bluewindsspecs
@time:2024/12/9 $ {TIME}
"""
import datetime

import pandas as pd


class ResponseData:
    def __init__(self, query_id):
        """
        :param query_id: 查询ID
        """
        self.response_table = pd.DataFrame()
        self.response_total_size: int = 0
        self.response_json_message: str = ''
        self.query_id: str = query_id
        self.query_type: str = ''
        self.country: str = ''
        self.time_start_seconds: int = 0
        self.time_end_seconds: int = 0
        self.time_start_classical_with_clock: str = '%Y-%m-%d %H:%M:%S'
        self.time_end_classical_with_clock: str = '%Y-%m-%d %H:%M:%S'
        self.time_start_classical: str = '%Y-%m-%d'
        self.time_end_classical: str = '%Y-%m-%d'
        self.channel_code: str = ''
        self.order_list: list = []
        self.customer_id: str = ''
        self.forecast_order_management_export_json: dict = {}

    @staticmethod
    def __seconds_to_iso(seconds: int) -> str:
        if not seconds:
            return "2000-01-01T00:00:00Z"
        return datetime.datetime.fromtimestamp(
            int(seconds), datetime.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

    def set_forecast_order_management_query(
            self, country: str, time_start_seconds: int, time_end_seconds: int,
            channel_code: str, customer_id: str, order_list: list):
        self.country = country
        self.time_start_seconds = time_start_seconds
        self.time_end_seconds = time_end_seconds
        self.channel_code = channel_code
        self.customer_id = customer_id
        self.order_list = order_list
        start_date = self.__seconds_to_iso(time_start_seconds)
        if time_end_seconds:
            end_date = self.__seconds_to_iso(time_end_seconds)
        else:
            end_date = datetime.datetime.now(
                datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        # 新版导出接口的 Query 参数
        self.forecast_order_management_export_json = {
            "Codes": order_list if order_list else [],
            "StartDate": start_date,
            "EndDate": end_date,
        }
