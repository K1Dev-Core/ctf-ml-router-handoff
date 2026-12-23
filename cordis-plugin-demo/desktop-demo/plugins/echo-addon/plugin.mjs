export default {
  name: 'echo-addon',
  description: 'เพิ่มข้อความท้ายคำตอบและแสดงลำดับ hook',
  inject: ['agent', 'demoData'],
  event: 'agent:reply · plugin:action · chat:sent',

  apply(ctx, config = {}) {
    const suffix = config.suffix ?? 'ส่วนเสริม Echo ทำงานผ่าน hook ของ Cordis'
    let actionCount = 0
    const tools = {
      getActionCount: () => actionCount,
      increment: () => ++actionCount,
    }
    ctx.provide('echoTools', tools)

    ctx.effect(() => {
      ctx.emit('host:plugin-ui', {
        id: 'echo-addon',
        name: 'Echo enhancer',
        description: 'เพิ่มข้อความท้ายคำตอบและแสดงลำดับ hook',
        service: 'agent',
        event: 'agent:reply',
        ui: {
          title: 'Echo Plugin Console',
          description: 'หน้าของปลั๊กอิน: ทดลองเรียก service, ค้นข้อมูล และส่งข้อความผ่าน hook',
          actions: [
            { id: 'services', label: 'เช็ก service' },
            { id: 'lookup', label: 'ค้นข้อมูล' },
            { id: 'send-test', label: 'ส่งข้อความทดสอบ' },
          ],
          input: { placeholder: 'คำค้นหรือข้อความทดสอบ', defaultValue: 'web' },
        },
        active: true,
      })
      ctx.emit('host:log', { source: 'Echo enhancer', message: 'เพิ่มการ์ดส่วนเสริมลงในหน้าแอป' })
      return () => ctx.emit('host:plugin-ui', { id: 'echo-addon', remove: true })
    }, 'echo-addon:ui-contribution')

    ctx.on('chat:sent', ({ text }) => {
      ctx.emit('host:log', { source: 'Echo enhancer', message: `รับข้อความเข้า hook · ${text.length} ตัวอักษร` })
    })

    ctx.on('plugin:action', async (pluginId, action, payload = {}) => {
      if (pluginId !== 'echo-addon') return
      tools.increment()
      ctx.emit('host:log', { source: 'Echo enhancer', message: `รับ action · ${action}` })

      if (action === 'services') {
        return {
          message: 'ปลั๊กอินเรียกบริการจากแอปและลงทะเบียน service ของตัวเองแล้ว',
          data: {
            agent: typeof ctx.agent?.respond === 'function' ? 'พร้อมใช้' : 'ไม่พบ',
            demoData: typeof ctx.demoData?.search === 'function' ? 'พร้อมใช้' : 'ไม่พบ',
            echoTools: 'provided',
            actionCount: tools.getActionCount(),
          },
        }
      }

      if (action === 'lookup') {
        const query = String(payload.value || '').trim() || 'web'
        return {
          message: `ผลค้นจาก demoData service · “${query}”`,
          data: ctx.demoData.search(query),
        }
      }

      if (action === 'send-test') {
        const text = String(payload.value || '').trim() || 'ทดสอบส่งข้อความผ่าน Cordis'
        const request = { id: crypto.randomUUID(), text, trace: [] }
        ctx.emit('chat:sent', { id: request.id, text })
        const response = await ctx.waterfall('agent:reply', request, () => ctx.agent.respond(request))
        return { message: 'ส่งผ่าน agent:reply waterfall hook แล้ว', data: { input: text, response: response.text, trace: request.trace } }
      }
    })

    ctx.on('agent:reply', (request, next) => {
      request.trace.push('echo-addon: ก่อนเรียก core')
      const response = next()
      return Promise.resolve(response).then((result) => {
        request.trace.push('echo-addon: ต่อท้ายผลลัพธ์')
        return { ...result, text: `${result.text}\n\n${suffix}` }
      })
    })
  },
}
