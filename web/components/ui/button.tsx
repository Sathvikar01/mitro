import { Button as ButtonPrimitive } from "@base-ui/react/button";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const look = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-lg text-base font-medium whitespace-nowrap transition-[background-color,border-color,color,transform] duration-200 ease-out select-none active:scale-[0.97] disabled:pointer-events-none disabled:opacity-55",
  {
    variants: {
      variant: {
        default: "bg-teal text-on-teal hover:bg-voice",
        // The two quiet ones: a second way on, and a small act beside the words.
        outline: "border-field hover:border-voice hover:bg-wash text-ink border bg-transparent",
        quiet: "bg-wash text-ink hover:bg-mark",
        ghost: "text-soft hover:bg-wash hover:text-ink",
        destructive: "bg-brick text-on-brick hover:brightness-110",
      },
      size: {
        default: "h-11 px-5",
        lg: "h-13 px-7",
        icon: "size-11",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

/** The look of a button for a link. The classes of the caller win. */
const buttonVariants = (props?: Parameters<typeof look>[0]) => cn(look(props));

function Button({
  className,
  variant,
  size,
  ...props
}: ButtonPrimitive.Props & VariantProps<typeof look>) {
  return (
    <ButtonPrimitive className={buttonVariants({ variant, size, className })} {...props} />
  );
}

export { Button, buttonVariants };
