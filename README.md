# 住院天数超转预警系统

> DRG/DIP住院天数超标预警工具

副标题：追踪患者住院天数接近 DRG/DIP 标杆时，自动预警哪些在院事件（医嘱、检查、手术等待）正在推动超期，输出风险清单和调整建议，帮助科室在超期前行动，减少医院 DRG 亏损。

## 核心功能

- **DRG标杆天数解析**：内置主要DRG类型标杆天数，支持自定义扩展
- **患者住院事件时序建模**：完整追踪入院、医嘱、检查、手术、会诊等全流程事件
- **超转风险评分**：智能计算超期风险等级（高/中/低）
- **LLM叙述报告生成**：自动生成超转原因归因和整改建议（需配置OpenAI API）
- **控制台友好CLI**：支持 dry-run 和示例数据，无需准备真实数据即可体验完整功能

## 技术栈

- **Python**：数据处理、规则引擎、CLI命令行、LLM报告生成

## 快速开始

### 安装依赖

```bash
# Python 依赖
pip install -r requirements.txt
```

### 体验完整功能（demo 模式）

```bash
# 使用内置示例数据演示
python -m src scan-patient --patient-id D001 --demo

# 批量预警列表
python -m src scan-all --demo

# 生成 HTML 仪表盘
python -m src generate-dashboard --demo --output dashboard.html
```

## 输出格式说明

### 控制台彩色输出

| 颜色 | 含义 |
|------|------|
| 红色 | 高危预警（超期≥5天或风险评分≥80） |
| 黄色 | 中危预警（超期2-4天或风险评分50-79） |
| 绿色 | 低危/正常（超期0-1天） |

### JSON输出模式

所有命令支持 JSON 输出，便于程序化调用：

```bash
python -m src scan-patient --patient-id D001 --demo
```

## 配置说明

配置文件位于 `~/.drg-alert-config.yaml`，首次使用自动创建默认配置。

```yaml
drg_data_path: ./data/drg_benchmark_days.csv  # DRG标杆数据路径（demo模式不使用）
patient_data_path: ./data/patient_events.csv  # 患者事件数据路径（demo模式不使用）
alert_threshold_days: 3  # 预警阈值（距离超期多少天开始预警）
current_date: "2026-03-29"  # 模拟当前日期（用于测试）
```

修改配置：

```bash
# 查看当前配置
python -m src config --show
```

## DRG标杆数据格式

`data/drg_benchmark_days.csv`：

```csv
drg_code,drg_name,benchmark_days,avg_cost,weight,dept_category
FB29,心脏起搏器更换,12,45000,1.5,心血管内科
GC13,腹腔镜胆囊切除,8,28000,1.2,普通外科
...
```

## 患者事件数据格式

`data/patient_events.csv`：

```csv
event_id,patient_id,event_type,event_time,drg_code,dept_name,description,cost,is_milestone
E001,P001,ADMISSION,2026-03-15 09:00,GC13,普通外科,入院,0,true
E002,P001,ORDER,2026-03-15 10:30,GC13,普通外科,长期医嘱：禁食,0,false
...
```

事件类型枚举：
- `ADMISSION`：入院
- `ORDER`：医嘱
- `EXAM`：检查
- `SURGERY`：手术
- `CONSULTATION`：会诊
- `MEDICATION`：用药
- `TRANSFER`：转科
- `DISCHARGE`：出院

## --demo 说明

- `--demo`：使用内置示例数据运行完整预警流程，无需准备任何数据文件

```bash
# 单患者扫描
python -m src scan-patient --patient-id D001 --demo

# 批量扫描
python -m src scan-all --demo
```

## 数据模拟器

内置患者数据模拟器，可生成符合真实分布的模拟数据：

```python
from src.patient_simulator import PatientSimulator

simulator = PatientSimulator()
patients = simulator.generate_population(30, drg_distribution={
    "GC13": 0.3,  # 30% 胆囊切除
    "FB29": 0.2,  # 20% 心脏起搏器
    # ...
})
simulator.save_to_csv(patients, "data/patient_events.csv")
```

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
