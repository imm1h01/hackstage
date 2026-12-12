function configuredOrigin(value) {
  if (!value) return null;
  const url = URL.parse(value);
  return url && ["http:", "https:"].includes(url.protocol) && url.origin === value ? url.origin : null;
}

export function appOrigin(request, value = process.env.VYBE_PUBLIC_ORIGIN) {
  return configuredOrigin(value) ?? request.nextUrl.origin;
}

export function isAppOrigin(request, value = process.env.VYBE_PUBLIC_ORIGIN) {
  const origin = value ? configuredOrigin(value) : request.nextUrl.origin;
  return Boolean(origin) && request.headers.get("origin") === origin;
}
