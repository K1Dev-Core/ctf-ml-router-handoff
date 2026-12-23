# Cordis Plugin Lab

เดโม Electron ขนาดเล็กที่ใช้ Cordis จัดการบริการและ lifecycle ของปลั๊กอิน พร้อมเว็บไซต์อธิบายแยกต่างหาก

## เริ่มใช้งาน

เปิด PowerShell ที่โฟลเดอร์ `desktop-demo` แล้วรัน:

```powershell
npm install
npm test
npm start
```

เปิดเว็บอธิบายโดยเปิด `presentation-site/index.html` ในเบราว์เซอร์

จากหน้าแอป กดปุ่ม **เปิดหน้าแยก** ในกล่อง UI ของปลั๊กอิน เพื่อเปิดปลั๊กอินเป็นหน้าต่างเดสก์ท็อปอีกบาน; หน้าต่างนี้ใช้ action จาก UI contribution และส่งไปยัง Cordis host ผ่าน IPC แบบจำกัด

กด **จัดการและตั้งค่าปลั๊กอิน** เพื่อดู `plugin.json` ของแต่ละตัว: ชื่อ, เวอร์ชัน, คำอธิบาย, icon, config form และรายการสิทธิ์ที่ปลั๊กอินประกาศ การบันทึก config จะเก็บไว้ใน Electron user data แล้วรีโหลด Fiber ของปลั๊กอิน

สิทธิ์ใน manifest ใช้แสดงข้อมูลประกอบการตรวจเท่านั้น ยังไม่มี sandbox บังคับจริง; โค้ดปลั๊กอินทำงานใน main process

## เพิ่ม/แก้ปลั๊กอิน

วางปลั๊กอินไว้ใน `desktop-demo/plugins/` ได้ 2 แบบ:

- ไฟล์เดี่ยวชื่อ `something.plugin.mjs`
- โฟลเดอร์ของปลั๊กอิน เช่น `my-addon/plugin.mjs`

ปลั๊กอินต้อง export Cordis component เป็น `default` และกำหนด `name` ไม่ซ้ำกัน ตัวอย่างใช้งานจริงหลายรูปแบบอยู่ที่ `desktop-demo/plugins/echo-addon/plugin.mjs` เปิดแอปแล้วกด **รีเฟรชปลั๊กอิน** เพื่อเพิ่ม อัปเดต หรือนำปลั๊กอินที่ลบออกออกจาก runtime โดยไม่ต้องปิดแอป

Echo enhancer สาธิตการทำงานเหล่านี้:

- `inject: ['agent', 'demoData']` ใช้ service ที่แอปหลักให้มา
- `ctx.provide('echoTools', ...)` เปิด service จากปลั๊กอินให้ส่วนอื่นเรียกใช้
- `ctx.on('chat:sent', ...)` รับ event หลังส่งข้อความ
- `ctx.on('agent:reply', (request, next) => ...)` hook คำตอบและส่งงานต่อให้ core
- `ctx.effect(...)` เพิ่ม UI แล้วถอด UI ตอน Cordis dispose plugin
- UI ของปลั๊กอินมีปุ่มเช็ก service, ค้นข้อมูลตัวอย่าง และส่งข้อความทดสอบ พร้อมแสดงผล action กลับในหน้าแอป
- ปุ่ม **เปิดหน้าแยก** เปิด UI ชุดเดียวกันในหน้าต่างเดสก์ท็อปอีกบาน หน้าต่างนั้นรับสถานะจาก Cordis host

รีเฟรชจะอ่านไฟล์ใหม่เทียบ SHA-256, โหลดไฟล์ที่เปลี่ยนด้วย module URL ใหม่, dispose Fiber เก่า และโหลดตัวใหม่ ไฟล์ที่หายไปจะถูก dispose

**ปลั๊กอินเป็น JavaScript ที่รันในโปรเซสหลักของแอป:** ใส่เฉพาะโค้ดที่เชื่อถือได้ เพราะปลั๊กอินเข้าถึงสิทธิ์ของโปรเซสนี้ได้ เดโมนี้ยังไม่มี sandbox หรือ permission isolation

## โครงสร้าง

- `desktop-demo/core/runtime.mjs` — สร้าง Cordis Context, ติดตั้งบริการ agent และเรียก waterfall hook
- `desktop-demo/plugins/echo-addon/plugin.mjs` — ปลั๊กอินตัวอย่าง พร้อมหน้าต่าง UI แยกและ action
- `desktop-demo/electron/` — หน้าต่าง Electron และ IPC แบบ context isolation
- `desktop-demo/ui/` — หน้าจอแชตและ inspector
- `desktop-demo/ui/plugins-manager.html` — หน้าจัดการ metadata, config และสิทธิ์
- `desktop-demo/plugins/echo-addon/plugin.json` — manifest ของปลั๊กอินตัวอย่าง
- `desktop-demo/tests/` — ทดสอบการโหลด/อัปเดต/ถอดปลั๊กอินและ action ต่าง ๆ
- `presentation-site/` — เว็บไซต์สรุปแนวคิดและวิธีทำงาน
- `REPORT_TH.md` — ผลทดสอบและข้อจำกัด

Cordis npm `4.0.0-rc.15`; upstream checkout commit `2d9c081d0c7e780739560032d1d77f06fa3362d4`. เผยแพร่ภายใต้ MIT License. API อาจเปลี่ยนได้ โปรดดู [repository](https://github.com/cordiverse/cordis).
