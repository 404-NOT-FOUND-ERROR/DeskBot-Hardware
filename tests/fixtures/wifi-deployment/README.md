# 安装事务测试输入

`partition-table.bin` 为公开 `upper-assets-8m` 布局的 4096 B 分区表扇区。前 3072 B 的 SHA-256 固定为 `245506195778fcca47a93c90b89c5031bdd7c7b727cb9f674febfd67317a0c8d`，与生产协议的 `TABLE_SHA` 一致。

测试 Flash 与 App 在 `tests/wifi_deployment_fixture.py` 中合成。该组合用于离线安装、回读与恢复测试，可在清理历史设备快照后独立运行。
