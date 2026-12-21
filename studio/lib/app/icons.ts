/** Studio's own copies of the brand icons (studio/public/studio/brand, copied from frontend/public/brand: keep them in step).
 *  They sit under /studio, which Caddy sends to this app, so Studio's tab icon, home-screen icon, alerts and error page never
 *  depend on the site's container: the two apps ship apart (deploy/gcp/vm_update.sh). */
export const STUDIO_ICONS = {
  mark: '/studio/brand/mark.svg',
  icon32: '/studio/brand/icon-32.png',
  icon192: '/studio/brand/icon-192.png',
  icon512: '/studio/brand/icon-512.png',
  appleTouch: '/studio/brand/apple-touch-icon.png',
}
