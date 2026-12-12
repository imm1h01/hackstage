import Link from "next/link";
import { ArrowUpRightIcon, BuildingsIcon, SparkleIcon, TrophyIcon, UsersThreeIcon } from "@phosphor-icons/react/ssr";
import { ToolHeader } from "@/components/intelligence-tools";

const modules = [
  { title: "Label Simulator", href: "/label", note: "Sign artists, compare campaigns and play through each release week.", icon: BuildingsIcon, tone: "lime" },
  { title: "AI Studio", href: "/studio", note: "Generate an artist campaign and review its allocation in the simulator.", icon: SparkleIcon, tone: "lilac" },
  { title: "Recruitment", href: "/recruitment", note: "Compare artists and manage your shortlist and outreach.", icon: UsersThreeIcon, tone: "blue" },
  { title: "A&R Arena", href: "/arena", note: "Pick the strongest artist for each of three scouting missions.", icon: TrophyIcon, tone: "yellow" },
];

export default function LabPage() {
  return <>
    <ToolHeader title="The Lab" label="LAB WORKSPACE" description="Find artists for your roster, plan their releases and test campaigns." />
    <div className="lab-grid">{modules.map(({ title, href, note, icon: Icon, tone }) => (
      <Link href={href} key={href} className={`lab-module tone-${tone}`}>
        <div><Icon size={28} weight="duotone" /><ArrowUpRightIcon size={18} /></div><h2>{title}</h2><p>{note}</p>
      </Link>
    ))}</div>
  </>;
}
