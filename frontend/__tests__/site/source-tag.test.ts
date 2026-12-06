/** Where a WhatsApp buyer found us rides in their first message (spec, 6 Dec 2026): "(page <slug>, src google)". */
import { sourceKey, tagMessage, withSource } from '@/lib/site/sourceTag'

describe('the source a WhatsApp message carries', () => {
  it('names the source as the backend does', () => {
    expect(sourceKey(undefined, {}, 'https://www.google.co.in/')).toBe('google')
    expect(sourceKey(undefined, { utm_source: 'chatgpt.com' }, undefined)).toBe('chatgpt')
    expect(sourceKey(undefined, {}, 'https://gemini.google.com/app')).toBe('gemini')
    expect(sourceKey(undefined, {}, 'https://www.perplexity.ai/search')).toBe('perplexity')
    expect(sourceKey(undefined, { gclid: 'x' }, 'https://www.google.com/')).toBe('google_ads')
    expect(sourceKey('fb_kharadi', {}, 'https://www.google.com/')).toBe('fb_kharadi')
    expect(sourceKey(undefined, {}, 'https://l.facebook.com/')).toBe('facebook')
    expect(sourceKey(undefined, {}, undefined)).toBe('direct')
  })

  it('goes inside the page tag, or at the end, and only once', () => {
    const page = "Hi, please send today's price sheet and floor plans for Maitri Meadows (page maitri-meadows-lohegaon)"
    expect(tagMessage(page, 'google')).toBe("Hi, please send today's price sheet and floor plans for Maitri Meadows (page maitri-meadows-lohegaon, src google)")
    expect(tagMessage('Similar options (page x-y, alt)', 'chatgpt')).toBe('Similar options (page x-y, alt, src chatgpt)')
    expect(tagMessage('Hi, I want a 2 BHK', 'direct')).toBe('Hi, I want a 2 BHK (src direct)')
    expect(tagMessage(tagMessage(page, 'google'), 'bing')).toBe(tagMessage(page, 'google'))
    // the visitor's id, so the website visit joins the lead
    expect(tagMessage('Hi (page abc)', 'google', '3f9a0c11b2d4')).toBe('Hi (page abc, src google, v 3f9a0c11b2d4)')
    expect(tagMessage(tagMessage('Hi (page abc)', 'google', '3f9a0c11b2d4'), 'bing')).toBe('Hi (page abc, src google, v 3f9a0c11b2d4)')
    expect(tagMessage('Hi', 'direct', 'not-hex!')).toBe('Hi (src direct)')
  })

  it('rewrites WhatsApp links with a message and leaves every other link alone', () => {
    const href = 'https://wa.me/919834256406?text=' + encodeURIComponent('Hi (page abc)')
    expect(decodeURIComponent(withSource(href, 'google').split('text=')[1])).toBe('Hi (page abc, src google)')
    expect(withSource('https://wa.me/919834256406', 'google')).toBe('https://wa.me/919834256406')
    expect(withSource('https://avasetu.in/projects/abc', 'google')).toBe('https://avasetu.in/projects/abc')
  })
})
