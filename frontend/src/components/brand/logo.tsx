import Image from "next/image";
import { cn } from "@/lib/utils";

/** aionos wordmark. Two raster variants so the navy lettering stays readable on the dark theme. */
export function Logo({ className, height = 22 }: { className?: string; height?: number }) {
  const width = Math.round((159 / 44) * height);
  return (
    <span className={cn("inline-flex items-center", className)}>
      <Image src="/aionos-logo.png" alt="aionos" width={width} height={height} priority className="dark:hidden" />
      <Image src="/aionos-logo-dark.png" alt="aionos" width={width} height={height} priority className="hidden dark:block" />
    </span>
  );
}
