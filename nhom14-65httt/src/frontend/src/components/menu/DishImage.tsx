import { useState } from "react";
import { dishImageUrl } from "../../utils/dishImage";
import "./dishImage.css";

export default function DishImage({
  src,
  name,
}: {
  src?: string | null;
  name: string;
}) {
  const url = dishImageUrl(src);
  return <ImageContent key={url ?? "empty"} url={url} name={name} />;
}

function ImageContent({ url, name }: { url: string | null; name: string }) {
  const [failed, setFailed] = useState(false);
  return (
    <div className="dish-image">
      {url && !failed ? (
        <img
          src={url}
          alt={`Ảnh món ${name}`}
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
        />
      ) : (
        <span>
          {failed ? "Chưa tải được ảnh món" : "Quán chưa thêm ảnh món"}
        </span>
      )}
    </div>
  );
}
