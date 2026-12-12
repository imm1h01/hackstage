import { CHANNELS } from './contracts.js';

export function audienceFor({ artist, campaign }) {
  const market = campaign.target_market ?? artist.country;
  const primary = campaign.target_audience ?? 'Listeners who already seek out ' + artist.genre + ' releases';
  return {
    primary_segment: primary,
    secondary_segment: 'Listeners who discover new ' + artist.genre + ' through performances or collaborators',
    interests: [artist.genre + ' discovery', 'The decisions behind a track', 'Artist-led performances'],
    discovery_habits: ['Hypothesis to test: an excerpt creates initial interest.', 'Hypothesis to test: an artist story or collaborator provides context before a release-link visit.'],
    platforms: [...new Set(campaign.channels.flatMap((id) => CHANNELS[id].platforms))].filter(Boolean).concat(
      campaign.channels.every((id) => !CHANNELS[id].platforms.length) ? ['In-person or editorial discovery'] : [],
    ),
    messaging: 'Lead with an identifiable sound or story from ' + artist.name +
      (market ? ' and check language and cultural fit in ' + market : '') + '. Ask for one measurable action per asset.',
  };
}

/** Produce distinct editorial, participation and performance concepts from the brief. */
export function generateFallbackConcepts(context) {
  const { artist, campaign } = context;
  const audience = audienceFor(context).primary_segment;
  const objective = campaign.objective ?? 'introducing the artist';
  const ideas = [
    {
      suffix: 'Cut Notes',
      tagline: 'Hear the choice that changed the track.',
      concept: 'An annotated studio diary traces one decision per episode, from first take to the finished version.',
      visual_direction: 'Frame close-up footage of instruments, track notes and session artifacts with numbered annotations.',
      storytelling: 'Set up a musical decision, play both artist-owned takes and explain the choice in one sentence.',
      content_formats: ['Two-take comparisons', 'Annotated session carousels', 'Production Q&A'],
      strategic_rationale: 'The production choices give listeners a concrete way to recognize the artist’s sound.',
    },
    {
      suffix: 'Open Listening Room',
      tagline: 'One track, different ways to hear it.',
      concept: 'A listening club invites fans to compare what they notice in the same excerpt, then features invited responses.',
      visual_direction: 'Build each asset as a prompt card with simple type and a small set of artist-owned photos.',
      storytelling: 'Introduce a prompt, gather opt-in responses and ask the artist to respond to two observations.',
      content_formats: ['Listening polls', 'Artist replies', 'Community recap'],
      strategic_rationale: 'Participation can surface the language listeners use for the music and inform follow-up messaging.',
    },
    {
      suffix: 'One Room, One Take',
      tagline: 'Hear it play out in the room.',
      concept: 'A sequence of live excerpts reveals how the artist translates the track from a recording into a performance.',
      visual_direction: 'Use warm practical lighting, continuous wide framing and captions with the location and take.',
      storytelling: 'Introduce the space, perform a recognizable passage, then describe one arrangement change.',
      content_formats: ['Live excerpts', 'Arrangement walkthroughs', 'Rehearsal photo notes'],
      strategic_rationale: 'Performance excerpts give the audience a standalone introduction and can be adapted for multiple placements.',
    },
  ];
  return {
    concepts: ideas.map(({ suffix, strategic_rationale, ...idea }) => ({
      name: artist.name + ' / ' + suffix,
      ...idea,
      target_audience: audience,
      strategic_rationale: 'For ' + artist.genre + ' and the objective "' + objective + '": ' + strategic_rationale,
    })),
  };
}

const CONTENT = [
  ['TikTok', 'The opening that won', 'Two-take comparison', 'Which opening would keep you listening?',
    'Play two cleared versions of the same opening, then reveal which one made the cut.',
    'Cut between labeled takes on the beat. Place a brief note from the artist after the reveal.',
    'Compare audience interest in two openings.', 'Comment with take A or take B.'],
  ['Instagram Reels', 'One decision in the studio', 'Behind-the-scenes Reel', 'This sound started with one small change.',
    'Tell the story of a changed rhythm or texture with a brief before-and-after demo.',
    'Pair artist narration with close-ups of the relevant instruments or session notes.',
    'Give the audience a specific detail to listen for.', 'Save this and listen for the change in the full track.'],
  ['Instagram Stories', 'Pick the next breakdown', 'Interactive Story', 'Which part should we unpack next?',
    'Offer a poll with two sections of the track and follow up on the result.',
    'Publish the poll, leave it open through your planned review window and post a cleared demo of the selected section.',
    'Find a topic that current followers want to revisit.', 'Vote for the section you want to hear.'],
  ['YouTube Shorts', 'From recording to room', 'Live performance excerpt', 'Here is how this part sounds in rehearsal.',
    'Show a continuous excerpt of a live arrangement the artist controls.',
    'Capture an uninterrupted performance, add accurate captions and pin the release link.',
    'Introduce the artist’s performance identity.', 'Hear the recorded version through the pinned link.'],
  ['YouTube Community', 'What stood out first?', 'Community discussion', 'Which moment stayed with you after the first listen?',
    'Invite listeners to describe one musical detail from an artist-cleared preview.',
    'Use a cleared still image and answer replies with short production notes.',
    'Collect qualitative signals for the next story angle.', 'Share the moment you noticed first.'],
  ['Organic social', 'A note from the session', 'Artist storytelling post', 'Here is what we changed before the final take.',
    'Publish a short note with one artist-owned session photo and the story of the change.',
    'Ask the artist for a first-person account, add the approved photo and include the tracked release link.',
    'Turn the artist story into release interest.', 'Listen through the release link and share what you hear.'],
];

/** Generate platform-specific ideas, with extra variety for single-platform briefs. */
export function generateFallbackContent(context) {
  const anchor = context.selected_concept?.name;
  const ideaFor = (row) => {
    const [platform, title, format, hook, concept, execution, objective, call_to_action] = row;
    return {
      title: context.artist.name + ' / ' + title, platform, format, hook,
      concept: concept + ' Use an example from ' + (anchor ?? context.artist.name + '’s ' + context.artist.genre + ' material') + '.',
      execution, objective, call_to_action,
    };
  };
  const ideas = CONTENT.filter(([platform]) => context.platforms.includes(platform)).map(ideaFor);
  if (ideas.length === 1) {
    const platform = ideas[0].platform;
    const video = ['TikTok', 'Instagram Reels', 'YouTube Shorts'].includes(platform);
    ideas.push(ideaFor([platform, 'Choose the next story', video ? 'Comment-led video' : 'Audience prompt',
      'Which story about this track should come next?', 'Invite listeners to choose between two artist-approved stories.',
      video ? 'Show the two choices on screen, then use an approved excerpt in the follow-up.' : 'Post both choices with an approved still and follow up on the responses.',
      context.campaign.objective ?? 'Find a follow-up theme the audience wants to explore.', 'Reply with your choice.']));
  }
  return { ideas };
}
