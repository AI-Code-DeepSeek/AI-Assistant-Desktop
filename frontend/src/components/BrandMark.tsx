type Props = {
  size?: number
  className?: string
}

/** AI Assistant 的静态四芒星标记：纯色、无渐变、无动效。 */
export function BrandMark({ size = 22, className = '' }: Props) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      aria-hidden="true"
      className={className}
      fill="currentColor"
    >
      <path d="M32 8 C33.6 21.5 37.8 26.4 56 32 C37.8 37.6 33.6 42.5 32 56 C30.4 42.5 26.2 37.6 8 32 C26.2 26.4 30.4 21.5 32 8 Z" />
    </svg>
  )
}