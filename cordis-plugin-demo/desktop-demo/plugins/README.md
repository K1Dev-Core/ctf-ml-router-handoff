# วางปลั๊กอินตรงนี้

รูปแบบที่ตัวโหลดรองรับ:

```text
plugins/
├── quick.plugin.mjs        # ไฟล์เดียว
└── my-addon/
    └── plugin.mjs          # ปลั๊กอินแบบโฟลเดอร์
```

ตัวอย่างขั้นต่ำ:

```js
export default {
  name: 'my-addon',
  description: 'ปลั๊กอินของฉัน',
  inject: ['agent'],
  apply(ctx) {
    ctx.on('agent:reply', (request, next) => {
      request.trace.push('my-addon ทำงาน')
      return next()
    })
  },
}
```

บันทึกไฟล์แล้วกด **รีเฟรชปลั๊กอิน** ในแอป ระบบจะโหลดไฟล์ใหม่ อัปเดตตัวเดิม หรือ dispose ปลั๊กอินที่ถูกลบออก

เมื่อปลั๊กอินส่ง `host:plugin-ui` พร้อม `ui` contribution แอปจะแสดงปุ่ม **เปิดหน้าแยก** และเปิด UI ในหน้าต่างของตัวเอง โดย action ยังส่งกลับไปทำงานผ่าน Cordis host

ปลั๊กอินเป็นโค้ด JavaScript ที่รันด้วยสิทธิ์ของโปรเซสหลัก ใช้เฉพาะ source ที่เชื่อถือได้ อย่าเอาไฟล์ที่ไม่รู้ที่มามาทดลองในโปรไฟล์เครื่องที่มีข้อมูลสำคัญ
