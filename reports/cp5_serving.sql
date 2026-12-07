-- market_overview
SELECT country_name, SUM(total_views) AS total_views,
               SUM(snapshots) AS snapshots, SUM(unique_videos) AS video_days,
               ROUND(AVG(engagement_rate), 6) AS avg_engagement_rate
        FROM daily_country
        WHERE year_month = '2026-10'
        GROUP BY country_name
        ORDER BY total_views DESC
        LIMIT 10

-- top_channels
SELECT country_name, channel_title, SUM(total_views) AS total_views,
               SUM(unique_videos) AS video_days, ROUND(AVG(engagement_rate), 6) AS avg_engagement_rate
        FROM daily_channel
        WHERE year_month = '2026-10' AND country_code = 'US'
        GROUP BY country_name, channel_title
        ORDER BY total_views DESC
        LIMIT 10

-- top_retention_videos
SELECT video_id, title, channel_title, retention_days, peak_views, avg_views_per_hour
        FROM video_lifetime
        WHERE country_code = 'US'
        ORDER BY retention_days DESC, peak_views DESC
        LIMIT 10
