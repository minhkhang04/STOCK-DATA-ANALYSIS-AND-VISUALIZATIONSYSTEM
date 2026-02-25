
from influxdb_client import InfluxDBClient, Point
from django.conf import settings

class InfluxDBConnection:
    def __init__(self):
        config = settings.INFLUXDB_CONFIG
        self.url = config['url']
        self.token = config['token']
        self.org = config['org']
        self.bucket = config['bucket']
        self.client = InfluxDBClient(
            url=self.url,
            token=self.token,
            org=self.org
        )

    def write_data(self, measurement, fields, tags=None, time=None):
        write_api = self.client.write_api()
        point = Point(measurement)
        for k, v in fields.items():
            point.field(k, v)
        if tags:
            for k, v in tags.items():
                point.tag(k, v)
        if time:
            point.time(time)
        write_api.write(bucket=self.bucket, record=point)

    def get_client(self):
        return self.client

    def delete_all_data(self):
        """
        Xóa tất cả dữ liệu trong bucket được chỉ định.
        """
        from datetime import datetime, timezone
        delete_api = self.client.delete_api()
        start = "1970-01-01T00:00:00Z"  # Thời điểm bắt đầu của Unix time
        stop = datetime.now(timezone.utc).isoformat()  # Thời điểm hiện tại
        
        print(f"\n⏳ Đang gửi yêu cầu xóa toàn bộ dữ liệu trong bucket '{self.bucket}'...")
        delete_api.delete(start, stop, '_measurement != ""', bucket=self.bucket, org=self.org)
        print(f"✅ Yêu cầu xóa dữ liệu đã được thực hiện.")

    def get_latest_timestamp(self, symbol):
        """
        Lấy timestamp mới nhất của một symbol trong InfluxDB.
        Trả về datetime object hoặc None nếu không có dữ liệu.
        """
        from datetime import datetime, timezone
        query_api = self.client.query_api()
        
        query = f'''
        from(bucket: "{self.bucket}")
          |> range(start: -5y)
          |> filter(fn: (r) => r["_measurement"] == "{symbol}")
          |> filter(fn: (r) => r["_field"] == "close")
          |> last()
        '''
        
        try:
            tables = query_api.query(query=query)
            for table in tables:
                for record in table.records:
                    return record.get_time()
            return None
        except Exception as e:
            print(f"⚠️ Lỗi khi lấy timestamp mới nhất cho {symbol}: {e}")
            return None

    def close(self):
        self.client.close()