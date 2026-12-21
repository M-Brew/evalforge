import {
  Card,
  CardContent,
  Typography,
} from "@mui/material";

export default function MetricCard({
  label,
  value,
  description,
}: {
  label: string;
  value: string | number;
  description?: string;
}) {
  return (
    <Card>
      <CardContent>
        <Typography
          color="text.secondary"
          variant="body2"
        >
          {label}
        </Typography>

        <Typography
          variant="h4"
          sx={{ my: 1, fontWeight: 700 }}
        >
          {value}
        </Typography>

        {description && (
          <Typography
            variant="caption"
            color="text.secondary"
          >
            {description}
          </Typography>
        )}
      </CardContent>
    </Card>
  );
}