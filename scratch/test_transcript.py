import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from youtube_transcript_api import YouTubeTranscriptApi

def test_list(video_id):
    try:
        print("Testing YouTubeTranscriptApi.list...")
        # Since 'list' is in Class attributes, let's see if it's a staticmethod/classmethod or instance method
        res = YouTubeTranscriptApi.list(video_id)
        print("Success calling YouTubeTranscriptApi.list!", type(res))
        return res
    except Exception as e:
        print(f"Failed list: {type(e).__name__}: {e}")

    try:
        print("Testing YouTubeTranscriptApi().list...")
        res = YouTubeTranscriptApi().list(video_id)
        print("Success calling YouTubeTranscriptApi().list!", type(res))
        return res
    except Exception as e:
        print(f"Failed instance list: {type(e).__name__}: {e}")

    try:
        print("Testing YouTubeTranscriptApi.fetch...")
        res = YouTubeTranscriptApi.fetch(video_id)
        print("Success calling YouTubeTranscriptApi.fetch!", type(res))
        return res
    except Exception as e:
        print(f"Failed fetch: {type(e).__name__}: {e}")

if __name__ == "__main__":
    test_list("TJOt44_NeXg")
