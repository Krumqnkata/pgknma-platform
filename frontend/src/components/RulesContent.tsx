import React from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { ShieldAlert, ShieldCheck } from 'lucide-react';

import { SiteText } from "@/components/pencil/SiteText";
import { useSiteContent } from "@/hooks/use-site-content";

const RulesContent: React.FC = () => {
  const { allowed, forbidden } = useSiteContent().rules;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center">
          <ShieldCheck className="mr-2 h-6 w-6 text-green-500" />
          <SiteText doc="rules" at="title" />
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-8"> {/* Increased space-y for better separation */}
        <div>
          <h3 className="font-semibold text-xl flex items-center mb-3"> {/* Larger heading */}
            <ShieldCheck className="mr-2 h-6 w-6 text-green-500" />
            Допустимо съдържание и поведение:
          </h3>
          <ul className="list-disc list-inside space-y-3 text-muted-foreground text-base"> {/* Larger text, more space */}
            {allowed.map((_, index) => (
              <li key={index}>
                <strong><SiteText doc="rules" at={["allowed", index, "title"]} />:</strong> <SiteText doc="rules" at={["allowed", index, "text"]} long />
              </li>
            ))}
          </ul>
        </div>

        <div className="border-t pt-8 border-gray-200 dark:border-gray-700"> {/* Separator */}
          <h3 className="font-semibold text-xl flex items-center mb-3"> {/* Larger heading */}
            <ShieldAlert className="mr-2 h-6 w-6 text-red-500" />
            Недопустимо и забранено съдържание/поведение:
          </h3>
          <ul className="list-disc list-inside space-y-3 text-muted-foreground text-base"> {/* Larger text, more space */}
            {forbidden.map((_, index) => (
              <li key={index}>
                <strong><SiteText doc="rules" at={["forbidden", index, "title"]} />:</strong> <SiteText doc="rules" at={["forbidden", index, "text"]} long />
              </li>
            ))}
          </ul>
        </div>

        <div className="pt-6 text-center text-sm text-gray-500 dark:text-gray-400"> {/* Footer text */}
          <p>
            <strong>Последици от нарушения:</strong> <SiteText doc="rules" at="consequences" long />
          </p>
          <p className="mt-2">
            <SiteText doc="rules" at="contact_note" />
          </p>
        </div>
      </CardContent>
    </Card>
  );
};

export default RulesContent;
