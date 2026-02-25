from django.urls import path
from . import views

urlpatterns = [
    path('test-influx/', views.test_influxdb, name='test_influx'),
    path('', views.home, name='index'), # Đường dẫn gốc sẽ là trang index.html
    path('select/', views.stock_selection, name='home'), # Trang chọn cổ phiếu sẽ là /select/
    path("data/<str:symbol>/", views.get_stock_data, name="stock_data"),
    path('save/<str:symbol>/', views.save_stock_to_influx, name='save_stock'),
    path('update-stocks/', views.update_stocks, name='update_stocks'),
    # THÊM LẠI: Đường dẫn cho biểu đồ chi tiết 3 ngày (mặc định)
    path("chart/<str:symbol>/", views.chart_view, name="chart_view"),
    path("chart/<str:symbol>/<str:period>/", views.chart_view_aggregated, name="chart_view_aggregated"),
    path("chart-7d/<str:symbol>/", views.chart_7d_view, name="chart_7d_view"),
    path("chart-30d/<str:symbol>/", views.chart_30d_view, name="chart_30d_view"),
    path("chart-year/<str:symbol>/", views.chart_year_view, name="chart_year_view"),
    path("chart-volume-by-hour/<str:symbol>/", views.volume_by_hour_view, name="volume_by_hour_view"),
    # THÊM DÒNG NÀY: Đăng ký URL cho view dự đoán
    path("api/prediction/<str:symbol>/", views.linear_regression_view, name="linear_regression_view"),
    # URL mới cho dự đoán đa biến
    path("api/multivariate-prediction/<str:symbol>/", views.multivariate_prediction_view, name="multivariate_prediction_view"),
    # URL mới cho trang so sánh tất cả cổ phiếu
    path("compare-all/", views.compare_all_stocks_view, name="compare_all_stocks"),
    # URL mới để đếm tổng số bản ghi
    path("api/total-records/", views.get_total_records_count, name="total_records_count"),
    # URL mới cho Dashboard
    path("dashboard/", views.dashboard_view, name="dashboard"),
    # URL mới cho ML Prediction với Random Forest
    path("ml-predict/<str:symbol>/", views.ml_prediction_view, name="ml_prediction"),
    path("ml/<str:symbol>/", views.ml_page_view, name="ml_page"),
    # URL cho Data Quality Dashboard
    path("data-quality/", views.data_quality_view, name="data_quality"),
    # URL cho Data Management
    path("data-management/", views.data_management_view, name="data_management"),
    path("api/check-data-status/", views.check_data_status, name="check_data_status"),
    path("api/load-historical-data/", views.load_historical_data_api, name="load_historical_data"),
    path("api/update-incremental-data/", views.update_incremental_data_api, name="update_incremental_data"),
]
