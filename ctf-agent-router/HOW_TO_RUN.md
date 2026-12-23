# วิธีรัน CTF Agent Router

เริ่มจาก [คู่มือภาษาไทย](เริ่มตรงนี้_คู่มือรันโมเดล.md) มีคำสั่งเทรน ทดสอบ และใช้ CSV แบบทีละขั้นตอน

## คำสั่งสั้นบน Windows

~~~powershell
.\run.bat setup
.\run.bat train
.\run.bat predict -InputCsv .\data\prediction_input_template.csv -OutputCsv .\reports\predictions.csv
.\run.bat evaluate
.\run.bat cv
~~~

- setup: สร้าง .venv และติดตั้ง requirements
- train: ฝึก ComplementNB สำหรับหมวด และ OvR Logistic Regression สำหรับ tool-family
- predict: รับ CSV ที่มี description หรือ prompt; category เป็นตัวเลือก
- evaluate: วัด held-out category 18 ข้อ และ held-out tool-family 14 ข้อ
- cv: รัน grouped cross-validation ของ category และ tool-family

รายละเอียดข้อมูลและไฟล์โมเดลใน [คู่มือภาษาไทย](เริ่มตรงนี้_คู่มือรันโมเดล.md)
