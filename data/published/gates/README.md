# 论文门实验与读出数据

五篇论文的数据按 CC BY 4.0 署名使用。工作台收录 118 个不同原始文件产生的 1,164 条一维曲线、97,772 个绘图点。同一次扫描的不同 I/Q 通道、观测结果和二维图的切线各计一条。数据库中的曲线条数不能用作独立实验次数。

| 论文、数据归档 | 本地收录 | 转换 |
| --- | --- | --- |
| Xiong 等，[论文](https://doi.org/10.1103/kfy3-bwgr)、[数据](https://doi.org/10.5281/zenodo.15661454) | 两批双比特 RB、四条总线双音谱、重复 CZ 门误差 | 使用作者处理后的 MATLAB 数组，保留 RB 原列序与误差；不导入文件名带括号的副本 |
| Sett 等，[论文](https://doi.org/10.1103/PRXQuantum.5.010327)、[数据](https://doi.org/10.5281/zenodo.10518321) | 六组腔线宽，共 336 条不同源端功率下的传输谱 | 取 I²+Q²。作者画图的六组谱使用笔记本中的原始归一化、裁窗和拟合参数，同轴叠加输入输出模型。其余谱使用文件的相对传输功率 |
| Singh 等，[论文](https://doi.org/10.1103/yxf3-jtx5)、[数据](https://doi.org/10.4121/cec2d36b-c31b-4c70-a66f-65d3ef7bd514.v1) | 第三次降温的 100 份有效 HDF5 采集，包含 Rabi、T₁、Ramsey、脉冲谱、条件振荡及 AllXY | 从原始坐标和通道取数。条件振荡按旁观比特 0°/180° 分组，取一个分析相位周期。未用已中止的扫描、空数组或第四次降温的文件 |
| Rudinger 等，[论文](https://doi.org/10.1103/PhysRevApplied.17.014014)、[数据](https://doi.org/10.5281/zenodo.5146074) | Q3 的 128 个电路，39 档延迟，每档每电路 1,024 次 | 按文档中的列名换算观测频率。带有中途读出的电路分四种联合结果，二元对照电路保留末次读出 1 的概率 |
| Gunyhó 等，[论文](https://doi.org/10.1038/s41928-024-01147-7)、[数据](https://doi.org/10.5281/zenodo.10000511) | 时间 Rabi、Ramsey、T₁、态相关读出谱、单次读出 | 按驱动频率、功率、脉冲时长或偏置切分原始 NetCDF 文件。I 与 Q 的 80 箱直方图保留两个制备条件下各 10,000 次采样的边际分布。横坐标为箱中心，按分量共享箱边界 |

三篇额外文献的访问链接列在 references.json。这些文献没有产生本地绘图点。各曲线记录原文件 SHA-256、轴、通道及选行，数值保留 12 位有效数字。只有 Sett 论文选中的六条曲线携带作者模型。这是作者对同批数据的拟合。

## 重建

使用 Python、NumPy、SciPy 和 h5py。从上表版本对应的数据页下载以下文件，运行时将路径替换为实际位置。数据属于原作者，使用时保留论文、作者、数据 DOI、[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 及上述处理说明。

1. Xiong 的 data.7z（MD5 5252168c35293de1d511e9257a09477e），解出 data 目录。
2. Sett 的 Figure1.zip（MD5 21054fc3793cdcf5e0a903f0d42e566f）。
3. Singh 的 Data from CD 3 for paper.zip（MD5 4cc5c667f22e654974cdb3ad4605b4e2）。
4. Rudinger 的 2103.03008.zip（MD5 051eaf6d854425618260796b82f25c98）。
5. Gunyhó 的 data-for-single-shot-readout-of-a-superconducting-qubit-using-a-thermal-detector.zip（MD5 345bfac9e0c129f4738bbc8702a06a5a），解出 data 目录。单文件 SHA-256 可在 manifest.json 曲线的 raw_sha256 核验。

```powershell
python extract.py --xiong xiong/data --sett Figure1.zip --singh "Data from CD 3 for paper.zip" --rudinger 2103.03008.zip --gunyho gunyho/data --out rebuilt.json
(Get-FileHash rebuilt.json).Hash -eq (Get-FileHash manifest.json).Hash
```
