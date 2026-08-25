const configuredAssetBaseUrl = import.meta.env.VITE_ASSET_BASE_URL || ''
const assetBaseUrl = (configuredAssetBaseUrl || import.meta.env.BASE_URL).replace(/\/$/, '')

export const whaleGirlLogoUrl = `${assetBaseUrl}/assets/whale-girl-logo.png`
export const whaleGirlHeroUrl = `${assetBaseUrl}/assets/whale-girl-hero.png`
