import { Button as ButtonPrimitive } from "@base-ui/react/button";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

// The primary button fills with aqua from below, like water that rises.
const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-lg text-base font-medium whitespace-nowrap transition-[background-size,background-color,border-color,color,transform] duration-300 ease-out select-none active:scale-[0.97] disabled:pointer-events-none disabled:opacity-55",
  {
    variants: {
      variant: {
        default:
          "bg-teal text-on-teal bg-[linear-gradient(var(--fill),var(--fill))] bg-[length:100%_0%] bg-bottom bg-no-repeat [--fill:#80d1cf] hover:bg-[length:100%_100%] hover:text-[#14302f] dark:[--fill:#b6e6e3]",
        outline: "border-field hover:border-voice hover:bg-wash text-ink border bg-transparent",
        quiet: "bg-wash text-ink hover:bg-mark",
        ghost: "text-soft hover:bg-wash hover:text-ink",
        destructive: "bg-brick text-on-brick hover:brightness-110",
      },
      size: {
        default: "h-11 px-5",
        lg: "h-13 px-7 text-[1.0625rem]",
        icon: "size-11",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

function Button({
  className,
  variant,
  size,
  ...props
}: ButtonPrimitive.Props & VariantProps<typeof buttonVariants>) {
  return (
    <ButtonPrimitive className={cn(buttonVariants({ variant, size, className }))} {...props} />
  );
}

export { Button, buttonVariants };
