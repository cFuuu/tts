"""建置期預先產生文字正規化快取。

上游把 WeTextProcessing 的規則快取寫在套件安裝目錄（root 擁有），
容器以一般使用者執行時無法建立，因此在建置時以 root 先產生一次。
"""

import time

t = time.perf_counter()
from indextts.utils.front import TextNormalizer  # noqa: E402

tn = TextNormalizer(enable_glossary=True)
tn.load()
print("zh/en 正規化：", tn.normalize("今天是3月1日，溫度25度。"), f"（{time.perf_counter() - t:.1f} 秒）")

t = time.perf_counter()
from indextts.utils.nemo_tn import normalize_text  # noqa: E402

print("ja 正規化：", normalize_text("今日は3月1日です。", "ja"), f"（{time.perf_counter() - t:.1f} 秒）")
