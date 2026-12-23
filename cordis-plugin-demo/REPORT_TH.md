# รายงาน Cordis Plugin Lab

## ผลที่ทำได้

- แอป Electron มีหน้าตาแชต พร้อมรายการปลั๊กอินและ event trace
- Cordis Context ลงทะเบียน `agent` service จาก AgentCore
- Echo enhancer ใช้ service injection, event listener และ waterfall hook; ปิดแล้ว dispose hook และ UI contribution
- ปุ่มรีเฟรชสแกนไฟล์ `.plugin.mjs` และโฟลเดอร์ `*/plugin.mjs`; เปรียบเทียบ SHA-256 เพื่อเพิ่ม, อัปเดต, ถอด หรือข้ามไฟล์เดิม
- หน้า UI ของ Echo enhancer เรียก service, ค้นข้อมูลจำลอง และส่งข้อความทดสอบผ่าน hook ได้
- ปุ่มเปิดหน้าแยกสร้าง BrowserWindow สำหรับ UI ของปลั๊กอิน; หน้าต่างได้รับ state update และแสดงเมื่อปลั๊กอินถูกถอด
- หน้าจัดการอ่าน manifest แสดงชื่อ, เวอร์ชัน, คำอธิบาย, icon, config form และรายการสิทธิ์ที่ประกาศ; config บันทึกและโหลด plugin ใหม่ได้
- มีเว็บไซต์อธิบายแยกจากตัวแอป

## ผลทดสอบจริง

รัน `npm test` ใน `desktop-demo`: ผ่าน 5 tests, ไม่ผ่าน 0.

- ทดสอบ service injection/provider, ค้นข้อมูลใน demoData, ส่งผ่าน waterfall hook และการแสดงผล action
- ทดสอบติดตั้ง, อัปเดต, รีเฟรชไฟล์เดิม, ถอดไฟล์ และโหลดแบบโฟลเดอร์
- ตรวจไฟล์ปลั๊กอินผิดรูปแบบแล้วรายงาน error โดยไม่ทำให้ core ล่ม
- ปฏิเสธข้อความว่างและข้อความยาวเกิน 2,000 ตัวอักษร

## ข้อจำกัด

- คำตอบเป็น mock ภายในเครื่อง ไม่ได้เชื่อมต่อ LLM หรือระบบภายนอก
- ยังไม่มี plugin marketplace, dynamic package install, permission model หรือ process sandbox
- ปลั๊กอินที่โหลดมีสิทธิ์รัน JavaScript ใน main process จึงควรใช้เฉพาะไฟล์ที่เชื่อถือได้
- Cordis upstream ระบุว่า API ยังไม่เสถียร; pin dependency ที่ `4.0.0-rc.15`
- ใช้สาธิตแนวคิด ไม่ใช่โครงสร้างพร้อม deploy

## แหล่งอ้างอิง

- [Cordis upstream repository](https://github.com/cordiverse/cordis)
- [Cordis primer](https://deepseek-harness.github.io/deepseek-harness/reference/cordis-primer)
