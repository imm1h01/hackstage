export const profileRoles = {
  manager: "Manager / label",
  ar: "A&R / scouting",
  artist: "Artist",
  marketing: "Marketing / PR",
  analyst: "Analyst",
  other: "Other",
};

export const profileLimits = { displayName: 60, organization: 100, primaryMarket: 80 };

export function profileFields(input) {
  const fields = Object.fromEntries(Object.keys(profileLimits).map((field) => [
    field, typeof input[field] === "string" ? input[field].trim() : "",
  ]));
  if (fields.displayName.length < 2) throw new Error("Your display name must be at least two characters.");
  if (!Object.hasOwn(profileRoles, input.workspaceRole)) throw new Error("Choose your role in the music industry.");
  if (!fields.organization) throw new Error("Enter your organization.");
  if (!fields.primaryMarket) throw new Error("Enter your primary market.");
  for (const [field, value] of Object.entries(fields)) {
    if (value.length > profileLimits[field] || /[\r\n\t]/.test(value)) throw new Error("Check the length and format of your entries.");
  }
  return {
    ...fields,
    workspaceRole: input.workspaceRole,
  };
}

export function isProfileComplete(profile) {
  if (!profile) return false;
  try {
    profileFields(profile);
    return true;
  } catch {
    return false;
  }
}
