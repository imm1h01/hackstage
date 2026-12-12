export const CHANNELS = Object.freeze({
  short_form_content: {
    label: 'Short-form video', platforms: ['TikTok', 'Instagram Reels', 'YouTube Shorts'],
    action: 'Cut two artist-owned clips with different openings and the same release link. Use the best opening for the next edit.',
    kpis: ['Completion rate', 'Release link clicks'], discovery: 4, conversion: 2,
  },
  creator_collaborations: {
    label: 'Creator collaborations', platforms: ['TikTok', 'Instagram Reels'],
    action: 'Pilot one creator brief with a cleared audio clip, a disclosure line and a unique tracking link. Expand only after reviewing the pilot.',
    kpis: ['Qualified visits', 'Cost per qualified visit'], discovery: 4, conversion: 2,
  },
  organic_social: {
    label: 'Organic social', platforms: ['Instagram Stories', 'YouTube Community', 'Organic social'],
    action: 'Pin the release link, show one production choice, then answer a recurring listener question in the next post.',
    kpis: ['Release link clicks', 'Saves'], discovery: 2, conversion: 4,
  },
  live_activations: {
    label: 'Live activations', platforms: [],
    action: 'Run one short listening session with a scannable release link. Assign a host to gather questions and record follow-up actions.',
    kpis: ['Attendance', 'QR link visits'], discovery: 2, conversion: 2,
  },
  playlist_promotion: {
    label: 'Playlist outreach', platforms: ['Spotify'],
    action: 'Pitch the track to relevant editors and curators using its listening context and a cleared preview. Track independent outcomes.',
    kpis: ['Qualified pitches', 'Verified placements'], discovery: 2, conversion: 3,
  },
  community_engagement: {
    label: 'Community engagement', platforms: ['YouTube Community', 'Organic social'],
    action: 'Invite listeners to a track discussion. Use an opt-in poll to choose the subject of the next behind-the-scenes post.',
    kpis: ['Meaningful replies', 'Returning participants'], discovery: 2, conversion: 4,
  },
  artist_collaborations: {
    label: 'Artist collaborations', platforms: ['Instagram Reels', 'YouTube Shorts'],
    action: 'Agree on contributor credits and publishing rights, then film a shared performance excerpt with one CTA across both accounts.',
    kpis: ['Collaborator referrals', 'Completion rate'], discovery: 3, conversion: 2,
  },
  press_pr: {
    label: 'Press and PR', platforms: [],
    action: 'Pitch outlets with a matching editorial focus using a private preview, a one-paragraph story angle and cleared press assets.',
    kpis: ['Editor replies', 'Referral visits'], discovery: 3, conversion: 1,
  },
});

export const PLATFORMS = Object.freeze([
  'TikTok', 'Instagram Reels', 'Instagram Stories', 'YouTube Shorts',
  'YouTube Community', 'Organic social',
]);

export const METRICS = Object.freeze([
  'momentum', 'acceleration', 'consistency', 'platform_diversity', 'audience_fit', 'saturation_risk',
]);

export const PRIORITIES = ['high', 'medium', 'low'];
export const PHASES = ['pre_launch', 'launch', 'post_launch'];
