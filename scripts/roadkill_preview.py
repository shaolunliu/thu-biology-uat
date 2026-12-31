"""一次性：在 Actions 上跑 update_roadkill.py，把結果印在 log（本機連不到外部 API）"""
import runpy, sys
sys.argv = ["update_roadkill.py", "--stdout"]
runpy.run_path("update_roadkill.py", run_name="__main__")
