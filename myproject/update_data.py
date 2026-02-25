"""
Script để cập nhật dữ liệu incremental vào InfluxDB.
Chạy script này để lấy dữ liệu mới mà không xóa dữ liệu cũ.
"""

import os
import sys
import django

# Setup Django
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')
django.setup()

from core.fetch_data import run_incremental_update, SYMBOLS

if __name__ == "__main__":
    print("="*80)
    print("CHƯƠNG TRÌNH CẬP NHẬT DỮ LIỆU INCREMENTAL")
    print("="*80)
    print("\nScript này sẽ tự động:")
    print("  1. Kiểm tra timestamp mới nhất của mỗi symbol trong InfluxDB")
    print("  2. Chỉ lấy dữ liệu mới từ timestamp đó đến hiện tại")
    print("  3. KHÔNG xóa dữ liệu cũ")
    print("\nLưu ý: Dữ liệu mới sẽ sử dụng field 'volume' (chữ thường)")
    print("="*80)
    
    # Chạy cập nhật incremental
    run_incremental_update(symbols=SYMBOLS)
    
    print("\n" + "="*80)
    print("ĐÃ HOÀN THÀNH CẬP NHẬT!")
    print("="*80)
