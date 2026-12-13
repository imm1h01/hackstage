import Image from "next/image";

export default function BrandMark() {
  return <span className="brand-mark" aria-hidden="true">
    <Image alt="" src="/vybe-logo.jpg" width={1536} height={1024} loading="eager" unoptimized />
  </span>;
}
