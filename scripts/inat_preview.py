"""一次性：在 Actions 上跑 update_inat.py，把結果印在 log（本機連不到 iNaturalist）"""
import runpy, sys
sys.argv = ["update_inat.py", "--stdout"]
runpy.run_path("update_inat.py", run_name="__main__")
