import React from 'react';
import { Check, Copy } from 'lucide-react';

/**
 * Smoothly cross-morphs between Lucide Copy and Check icons without layout shift.
 */
export function CopyMorphIcon({ copied, className = 'h-3.5 w-3.5' }) {
  return (
    <span className={`relative inline-flex shrink-0 items-center justify-center ${className}`}>
      <Copy
        aria-hidden="true"
        className={`absolute inset-0 ${className} transition-all duration-200 ease-out ${
          copied
            ? 'scale-50 -rotate-45 opacity-0'
            : 'scale-100 rotate-0 opacity-100'
        }`}
      />
      <Check
        aria-hidden="true"
        strokeWidth={2.4}
        className={`absolute inset-0 ${className} text-confirmed transition-all duration-200 ease-out ${
          copied
            ? 'scale-100 rotate-0 opacity-100'
            : 'scale-50 rotate-45 opacity-0'
        }`}
      />
    </span>
  );
}
